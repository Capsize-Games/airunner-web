# AI Runner Web Client

The React, TypeScript, and Vite web frontend (`@airunner/client`) for AI Runner.

## Overview

This package provides the framework web UI that connects to the AI Runner backend API (`/api/v1/*`):

- **AI Chat**: WebSocket-backed streaming chat with Markdown/KaTeX rendering, model and provider pickers, conversation history, and optional edge TTS/STT controls.
- **Settings**: Configuration panels for agent preferences, user settings, appearance, language, and (in edge mode) TTS, STT, memory, prompt templates, image export, keyboard shortcuts, and third-party services.
- **Knowledge Base and Documents**: Document upload and RAG management panels.
- **Model Downloads**: Download manager and progress tray for edge model downloads.
- **Extensions and Product Builds**: Loads runtime extensions via `virtual:extensions` (`vite-plugin-extensions.ts`) and swaps the app shell root via `virtual:app-root` (`vite-plugin-project-root.ts`) when `AIRUNNER_PROJECT` is set (for example `AIRUNNER_PROJECT=uwuchat`).

## Development

### Prerequisites

- Node.js 22+ and npm
- A running AI Runner backend (`airunner-daemon` on port 8188 by default, or `airunner-server` on port 8080)

### Getting Started

```bash
cd client
npm install
npm run dev
```

The dev server starts on `http://localhost:5173` (overridable via `VITE_PORT`) and proxies `/api/v1` HTTP and WebSocket requests to `http://127.0.0.1:8188` by default. Set `VITE_API_PROXY_TARGET` to target a different backend address (for example `http://localhost:8080` for Docker or `airunner-server`).

To run the UwUChat product shell instead of the standalone framework UI:

```bash
AIRUNNER_PROJECT=uwuchat npm run dev
```

### Scripts

```bash
npm run build      # TypeScript check (tsc -b) and production bundle to dist/
npm test           # Run Vitest unit tests once
npm run test:watch # Run Vitest in watch mode
npm run lint       # Run ESLint
npm run check:i18n # Validate translation keys
```

### Troubleshooting

#### `Failed to resolve import "/app/extensions" from "virtual:extensions"`

Extensions are wired into the client at build time by [`vite-plugin-extensions.ts`](./vite-plugin-extensions.ts), which generates a `virtual:extensions` module and resolves `@extensions/...` imports to absolute paths under `../extensions` (permitted via `server.fs.allow` in [`vite.config.ts`](./vite.config.ts)).

In Vite 8, calling `this.addWatchFile()` on a directory adds that directory to the module's `_addedImports`, which import analysis tries to resolve as a module, failing on cold starts. [`vite-plugin-extensions.ts`](./vite-plugin-extensions.ts) avoids this by watching `../extensions` through `server.watcher.add()` in `configureServer()` and invalidating `virtual:extensions` on change. Never pass a directory to `this.addWatchFile()`.

## Architecture

The web client talks to the AI Runner backend over REST and WebSocket endpoints under `/api/v1/*`. It runs no AI models in the browser; LLM, image generation, TTS, and STT workloads run in the backend server and its managed runtimes.

## Using Icons

Icons come from [lucide-react](https://lucide.dev/icons/) (`^1.17.0`). Use `lucide-react` components rather than writing inline `<svg>` tags.

### Static Import (Preferred)

Import components directly from `lucide-react` when the icon is known at build time:

```tsx
import { LassoSelect, SquareDashed, Brush } from "lucide-react";

<LassoSelect size={14} strokeWidth={1.75} />
```

### Dynamic Lookup

When the icon name is resolved at runtime (for example from configuration), use [`LucideIcon`](src/components/shared/LucideIcon.tsx), which maps kebab-case icon names to `lucide-react` components:

```tsx
import LucideIcon from "@/components/shared/LucideIcon";

<LucideIcon name="bot-message-square" size={16} />
```

If an icon is not yet registered in [`LucideIcon`](src/components/shared/LucideIcon.tsx), add both its import and its `MAP` entry.

## Project Structure

- `src/`: TypeScript and React source files
  - `api/`: REST client modules (`chat.ts`, `art.ts`, `downloads.ts`, `settings.ts`)
  - `components/`: React components grouped by area (`admin/`, `chat/`, `documents/`, `downloads/`, `layout/`, `markdown/`, `panels/`, `settings/`, `shared/`)
  - `context/`: React contexts (`DeploymentContext.tsx`)
  - `features/`: Feature modules (`api/`, `edge/`, `events/`, `llm/`, `tts/`)
  - `hooks/`: Custom React hooks and raw IndexedDB storage helpers
  - `styles/`: SCSS and CSS module stylesheets
  - `types/`: TypeScript API and virtual-module type definitions
  - `utils/`: Shared client utilities
  - `__tests__/`: Top-level client tests
- `public/`: Static assets (`favicon.svg`, `icons.svg`, callback page)
- `scripts/`: Client helper scripts (`check-i18n.js`)
