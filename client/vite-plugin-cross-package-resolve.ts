import * as path from "path";
import type { Plugin } from "vite";

/**
 * Fixes bare-specifier resolution (`react`, `react-i18next`, ...)
 * for `.ts`/`.tsx` files that live outside `client/`'s own
 * directory: product files under `projects/<name>/client/`,
 * extension files under `extensions/<name>/client/`.
 *
 * Vite/Node's `node_modules` walk-up only reaches `client/node_modules`
 * from an importer that is itself under `client/` — a file outside
 * that root walks up through `projects/`, the repo root, etc. and
 * never finds it. Re-anchors the bare import against a synthetic
 * path inside `client/src/` (its directory is all that matters —
 * the file need not exist) so Vite's own resolver walks the correct
 * `node_modules` tree instead.
 */
export function crossPackageResolvePlugin(): Plugin {
  const clientRoot = path.resolve(__dirname) + path.sep;
  const repoRoot = path.resolve(__dirname, "..") + path.sep;
  const srcAnchor = path.resolve(__dirname, "src", "index.tsx");

  return {
    name: "airunner-cross-package-resolve",
    enforce: "pre",

    async resolveId(id, importer) {
      // Only bare specifiers (react, react-i18next, ...) need this —
      // relative imports resolve fine on their own directory tree.
      if (!importer || id.startsWith(".") || path.isAbsolute(id)) {
        return null;
      }
      if (!importer.startsWith(repoRoot)) return null;
      // Importer is already inside client/ — normal resolution works.
      if (importer.startsWith(clientRoot)) return null;

      return this.resolve(id, srcAnchor, { skipSelf: true });
    },
  };
}
