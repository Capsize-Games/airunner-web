import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { cancelArtJob, generateArtImage } from "../local_workspace/artClient";
import {
  blobToDataUrl,
  deleteAttachmentBlobs,
  objectUrlForBlob,
  persistPendingAttachments,
  revokeAllObjectUrls,
  revokeObjectUrl,
} from "../local_workspace/attachments";
import type { VisionImageInput } from "../local_workspace/directChatClient";
import { onLocalSignal } from "../local_workspace/localSync";
import type { LocalMessage, LocalProviderConfig, MessagePart } from "../local_workspace/types";
import { uuidv4 } from "../local_workspace/uuid";
import {
  collectBlobIdsFromMessages,
  isModelVisionCapable,
  validatePendingFiles,
  type PendingAttachment,
} from "./localAttachmentHelpers";

export type { PendingAttachment };

export function useLocalAttachmentsAndArt(params: {
  activeId: string;
  provider: LocalProviderConfig;
  onStatusNote: (msg: string) => void;
}) {
  const { activeId, provider, onStatusNote } = params;
  const { t } = useTranslation();
  const [pending, setPending] = useState<PendingAttachment[]>([]);
  const [attachWarn, setAttachWarn] = useState("");
  const [nonVisionDismissed, setNonVisionDismissed] = useState(false);
  const [imageBusy, setImageBusy] = useState(false);
  const [imageProgress, setImageProgress] = useState<number | null>(null);

  const pendingRef = useRef<PendingAttachment[]>([]);
  pendingRef.current = pending;
  const artAbortRef = useRef<AbortController | null>(null);
  const artJobIdRef = useRef<string>("");

  const visionCapable = useMemo(() => isModelVisionCapable(provider), [provider]);
  const nonVisionMsg = t("localChat.attach.non_vision_warn");

  useEffect(() => {
    for (const p of pendingRef.current) revokeObjectUrl(p.id);
    setPending([]);
  }, [activeId]);

  const hasPendingImage = useMemo(
    () => pending.some((p) => p.mime.startsWith("image/")),
    [pending],
  );
  const nonVisionWarn =
    hasPendingImage && !visionCapable && !nonVisionDismissed ? nonVisionMsg : "";

  useEffect(() => {
    if (!hasPendingImage) setNonVisionDismissed(false);
  }, [hasPendingImage]);

  useEffect(() => {
    const unsub = onLocalSignal((signal) => {
      if (signal === "uwuchat-wipe") artAbortRef.current?.abort();
    });
    return () => {
      unsub();
      artAbortRef.current?.abort();
      revokeAllObjectUrls();
    };
  }, []);

  const attachmentUrls = useMemo(
    () => Object.fromEntries(pending.map((p) => [p.id, p.url])),
    [pending],
  );

  const visionImages: VisionImageInput[] = useMemo(
    () =>
      pending
        .filter((p) => p.mime.startsWith("image/") && p.dataUrl)
        .map((p) => ({ blobId: p.id, dataUrl: p.dataUrl ?? "", mime: p.mime })),
    [pending],
  );

  const handleFiles = useCallback(
    async (files: FileList | File[]) => {
      setAttachWarn("");
      const { accepted, error } = await validatePendingFiles(
        files,
        pendingRef.current.length,
        t("localChat.attach.rejected"),
      );
      if (error) setAttachWarn(error);
      if (accepted.length > 0) {
        if (accepted.some((a) => a.mime.startsWith("image/"))) setNonVisionDismissed(false);
        setPending((prev) => [...prev, ...accepted]);
      }
    },
    [t],
  );

  const removePending = useCallback((id: string) => {
    revokeObjectUrl(id);
    setAttachWarn("");
    setPending((prev) => prev.filter((p) => p.id !== id));
  }, []);

  const commitPending = useCallback(async (): Promise<{
    parts: MessagePart[];
    vision: VisionImageInput[];
  }> => {
    const items = [...pendingRef.current];
    if (items.length === 0) return { parts: [], vision: [] };
    await persistPendingAttachments(
      items.map((p) => ({ blobId: p.id, blob: p.blob, mime: p.mime, name: p.name })),
    );
    const parts: MessagePart[] = items.map((p) =>
      p.mime.startsWith("image/")
        ? { kind: "image", blobId: p.id, mime: p.mime, name: p.name }
        : { kind: "file", blobId: p.id, name: p.name, mime: p.mime },
    );
    const vision: VisionImageInput[] = items
      .filter((p) => p.mime.startsWith("image/") && p.dataUrl)
      .map((p) => ({ blobId: p.id, dataUrl: p.dataUrl ?? "", mime: p.mime }));
    for (const p of items) revokeObjectUrl(p.id);
    setPending([]);
    return { parts, vision };
  }, []);

  const cancelImageGen = useCallback(() => {
    artAbortRef.current?.abort();
    const jobId = artJobIdRef.current;
    if (jobId) {
      artJobIdRef.current = "";
      void cancelArtJob(provider.baseUrl, provider.apiKey, jobId).catch(() => {});
    }
  }, [provider.apiKey, provider.baseUrl]);

  const runArtJob = useCallback(
    async (promptText: string) => {
      if (provider.kind !== "airunner") throw new Error(t("localChat.art.airunner_only"));
      const ctl = new AbortController();
      artAbortRef.current = ctl;
      artJobIdRef.current = "";
      setImageBusy(true);
      setImageProgress(0);
      try {
        const { blob } = await generateArtImage({
          origin: provider.baseUrl,
          token: provider.apiKey,
          prompt: promptText.trim() || t("localChat.art.default_prompt"),
          model: "zimage",
          signal: ctl.signal,
          onJobId: (id) => {
            artJobIdRef.current = id;
          },
          onProgress: (p) => setImageProgress(p),
        });
        const blobId = `art-${uuidv4()}`;
        await persistPendingAttachments([
          { blobId, blob, mime: "image/png", name: "generated.png" },
        ]);
        return { blobId, blob };
      } finally {
        artJobIdRef.current = "";
        artAbortRef.current = null;
        setImageBusy(false);
        setImageProgress(null);
      }
    },
    [provider.apiKey, provider.baseUrl, provider.kind, t],
  );

  const handleGenerateImage = useCallback(
    async (promptDraft: string) => {
      if (!activeId || imageBusy) return;
      try {
        const { blobId, blob } = await runArtJob(promptDraft);
        const url = objectUrlForBlob(blobId, blob);
        const dataUrl = await blobToDataUrl(blob).catch(() => undefined);
        setPending((prev) => [
          ...prev,
          { id: blobId, name: "generated.png", mime: "image/png", url, dataUrl, blob },
        ]);
        setNonVisionDismissed(false);
        onStatusNote(t("localChat.art.ready_note"));
      } catch (err) {
        setAttachWarn(err instanceof Error ? err.message : t("localChat.art.failed"));
      }
    },
    [activeId, imageBusy, onStatusNote, runArtJob, t],
  );

  const generateSlashImage = useCallback(
    async (prompt: string) => {
      const { blobId } = await runArtJob(prompt);
      return { blobId, mime: "image/png", name: "generated.png" };
    },
    [runArtJob],
  );

  const removeMessageBlobs = useCallback((messages: LocalMessage[]) => {
    const ids = collectBlobIdsFromMessages(messages);
    if (ids.length > 0) void deleteAttachmentBlobs(ids).catch(() => {});
  }, []);

  return {
    pending,
    attachWarn,
    nonVisionWarn,
    clearAttachWarn: () => {
      setAttachWarn("");
      setNonVisionDismissed(true);
    },
    imageBusy,
    imageProgress,
    visionCapable,
    attachmentUrls,
    visionImages,
    handleFiles,
    removePending,
    commitPending,
    handleGenerateImage,
    generateSlashImage,
    cancelImageGen,
    removeMessageBlobs,
  };
}
