# Art runtime contract for headless clients (as implemented)

Status: describes the tree as of `ef01d52d6`. The old HTTP surface
(`POST /api/v1/art/generate`, `/status`, `/result`, `/unload`,
`/models` with `X-Airunner-Token`) was removed in the HTTP-to-WebSocket
migration and is not coming back implicitly — whether to restore any
HTTP shim is tracked in #342. What below exists and works.

## Transports

| Surface | Endpoint | Use for |
|---|---|---|
| App WebSocket | `/api/v1/art/ws` | Interactive generation with job progress (what the art client uses) |
| Daemon WebSocket | `/api/v1/art/daemon/ws` | Headless request/response envelopes (what factory generators use) |
| Events RPC (HTTP) | `/api/v1/art/options`, `/api/v1/art/bootstrap`, `/api/v1/art/remove-background` | Capability discovery, setup, background removal |

Auth everywhere is the account JWT. Browsers pass it as
`?token=<jwt>` on the WebSocket URL (see `wsTokenSuffix` in
`client/src/api/client-base.ts`); missing/invalid credentials close
the socket with code 4001.

## Daemon WebSocket (headless flow)

Connect to `/api/v1/art/daemon/ws`, then send JSON envelopes:

```json
{"action": "generate", "request_id": "abc123", "payload": {"prompt": "..."}}
```

Actions: `generate` (alias `invoke`), `cancel`, `status` (alias
`health`), `unload`. Every reply is correlated:

```json
{"type": "response", "request_id": "abc123", "status": "succeeded"}
```

Failures come back as `{"type": "response", "request_id": ...,
"status": "failed", "error": ...}`. Unknown actions get the same
shape with an `unknown action` error. A `status` round-trip that
answers `succeeded` proves transport only — it says nothing about
whether a worker or any model is registered (see below).

## App WebSocket (interactive flow)

Connect to `/api/v1/art/ws` and send a flat message (no envelope).
Dispatch is on the `type` field (`generate`, `cancel`, `unload`):

```json
{
  "type": "generate",
  "prompt": "a lake at dusk",
  "negative_prompt": "",
  "width": 1024, "height": 1024,
  "steps": 20, "cfg_scale": 7.5,
  "seed": 1234,
  "num_images": 1,
  "model": null, "version": null, "scheduler": null,
  "pipeline": null, "strength": null, "image_b64": null
}
```

Only `prompt` is required; the rest take the defaults shown
(`strength`/`image_b64` select img2img when present). The server
creates a job immediately and streams progress:

```json
{"type": "progress", "job_id": "...", "progress": 42}
{"type": "complete", "job_id": "...", "image": "<base64 png>"}
```

Errors arrive as `{"type": "error", ...}` (missing prompt, failed
run, unknown job). Cancel with `{"type": "cancel", "job_id": ...}`;
free VRAM with `{"type": "unload", "model_id": ...}`. Progress stays
at 0 while the model loads — the client treats that as indeterminate.

## Events RPC (HTTP)

- `GET /api/v1/art/options` → registered versions/precisions.
  Empty arrays mean no art worker is registered on this server.
- `GET /api/v1/art/bootstrap` → setup payload for the art runtime.
- `POST /api/v1/art/remove-background` → background removal.
  Backed by RMBG-2.0 (CC BY-NC 4.0): bodies with `factory_job`
  set are refused with 403. Factory jobs must not use this route.

## Deployment precondition

A bare server answers `status` but cannot generate: it needs an art
worker plus downloaded models (SDXL/Z-Image under
`~/.local/share/airunner/art/models/`). Wiring that into the
reference deployment, or documenting the local-daemon path that has
it, is the remaining ops half of #342.
