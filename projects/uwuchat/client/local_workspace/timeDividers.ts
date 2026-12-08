export const TIME_GAP_MS = 4 * 60 * 60 * 1000;

export function isTimeGap(prevIso: string, nextIso: string): boolean {
  const prev = Date.parse(prevIso);
  const next = Date.parse(nextIso);
  if (!Number.isFinite(prev) || !Number.isFinite(next)) return false;
  return next - prev >= TIME_GAP_MS;
}

export function formatMessageTime(iso: string, locale = "en"): string {
  const ms = Date.parse(iso);
  if (!Number.isFinite(ms)) return "";
  try {
    return new Intl.DateTimeFormat(locale, {
      hour: "numeric",
      minute: "2-digit",
    }).format(new Date(ms));
  } catch {
    return new Date(ms).toISOString().slice(11, 16);
  }
}

export function formatGapLabel(iso: string, locale = "en"): string {
  const ms = Date.parse(iso);
  if (!Number.isFinite(ms)) return "";
  try {
    return new Intl.DateTimeFormat(locale, {
      month: "short",
      day: "numeric",
      hour: "numeric",
      minute: "2-digit",
    }).format(new Date(ms));
  } catch {
    return new Date(ms).toISOString().slice(0, 16).replace("T", " ");
  }
}
