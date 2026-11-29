import * as fs from "fs";
import * as path from "path";
import type { Plugin } from "vite";

const VIRTUAL_MODULE_ID = "virtual:app-root";
const RESOLVED_VIRTUAL_MODULE_ID = "\0" + VIRTUAL_MODULE_ID;

/**
 * Resolves the app's root component: `AIRUNNER_PROJECT`'s own
 * `App.tsx` when it provides one, otherwise the framework's.
 *
 * This is the one place a project's UI is genuinely a different
 * shell rather than a variation on the framework's — every other
 * override lives entirely within the project's own `client/` tree
 * (imported via ordinary relative paths there) or is a framework
 * component the project imports directly via `@/` (see AGENTS.md's
 * Framework/Project Separation section). Replaces
 * `vite-plugin-project.ts`'s filesystem-wide path substitution,
 * which required both trees present in one working copy and could
 * not survive a repo split (plan phase 3a, issue #256).
 */
export function projectRootPlugin(): Plugin {
  const rootDir = path.resolve(__dirname, "..");
  const frameworkAppPath = path.resolve(__dirname, "src", "App.tsx");

  return {
    name: "airunner-project-root",

    resolveId(id) {
      if (id === VIRTUAL_MODULE_ID) return RESOLVED_VIRTUAL_MODULE_ID;
      return null;
    },

    load(id) {
      if (id !== RESOLVED_VIRTUAL_MODULE_ID) return null;

      const project = process.env.AIRUNNER_PROJECT;
      const projectAppPath = project
        ? path.join(rootDir, "projects", project, "client", "App.tsx")
        : null;

      const appPath =
        projectAppPath && fs.existsSync(projectAppPath)
          ? projectAppPath
          : frameworkAppPath;

      return `export { default } from ${JSON.stringify(appPath)};\n`;
    },
  };
}
