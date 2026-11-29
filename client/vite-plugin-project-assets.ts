import * as fs from "node:fs";
import * as path from "node:path";
import type { Plugin } from "vite";

const CONTENT_TYPES: Record<string, string> = {
  ".gif": "image/gif",
  ".ico": "image/x-icon",
  ".jpeg": "image/jpeg",
  ".jpg": "image/jpeg",
  ".js": "text/javascript; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".png": "image/png",
  ".svg": "image/svg+xml",
  ".webmanifest": "application/manifest+json; charset=utf-8",
  ".webp": "image/webp",
};

function projectAssetsDir(): string | null {
  const project = process.env.AIRUNNER_PROJECT;
  if (!project) return null;
  const projectsRoot = path.resolve(__dirname, "..", "projects");
  const projectRoot = path.resolve(projectsRoot, project);
  const clientRoot = path.join(projectRoot, "client");
  const publicRoot = path.join(clientRoot, "public");
  if (!containsPath(projectsRoot, projectRoot)) {
    throw new Error("AIRUNNER_PROJECT must name a project under projects/.");
  }
  if (!fs.existsSync(publicRoot)) return null;
  for (const directory of [projectsRoot, projectRoot, clientRoot, publicRoot]) {
    if (fs.lstatSync(directory).isSymbolicLink()) {
      throw new Error(`Project public asset directory cannot be a symlink: ${directory}`);
    }
  }
  const realProjectsRoot = fs.realpathSync(projectsRoot);
  const realProjectRoot = fs.realpathSync(projectRoot);
  const realPublicRoot = fs.realpathSync(publicRoot);
  if (!containsPath(realProjectsRoot, realProjectRoot) ||
      !containsPath(realProjectRoot, realPublicRoot)) {
    throw new Error("Project public asset directory escapes projects/.");
  }
  return realPublicRoot;
}

function containsPath(root: string, candidate: string): boolean {
  return candidate === root || candidate.startsWith(root + path.sep);
}

function assertNoSymlinks(root: string, directory = root): void {
  for (const entry of fs.readdirSync(directory, { withFileTypes: true })) {
    const item = path.join(directory, entry.name);
    if (entry.isSymbolicLink()) {
      throw new Error(`Project public asset cannot be a symlink: ${item}`);
    }
    if (entry.isDirectory()) assertNoSymlinks(root, item);
    const resolved = fs.realpathSync(item);
    if (!containsPath(root, resolved)) {
      throw new Error(`Project public asset escapes its root: ${item}`);
    }
  }
}

/** Adds a product's public assets alongside framework public assets. */
export function projectAssetsPlugin(): Plugin {
  const root = projectAssetsDir();
  if (!root) return { name: "airunner-project-assets" };
  let outputDir = "";

  return {
    name: "airunner-project-assets",
    configResolved(config) {
      outputDir = path.resolve(config.root, config.build.outDir);
    },
    configureServer(server) {
      server.middlewares.use((request, response, next) => {
        const pathname = request.url?.split("?", 1)[0];
        if (!pathname || pathname === "/") return next();
        let decoded: string;
        try {
          decoded = decodeURIComponent(pathname);
        } catch {
          return next();
        }
        const candidate = path.resolve(root, `.${decoded}`);
        if (!containsPath(root, candidate) || !fs.existsSync(candidate)) {
          return next();
        }
        const info = fs.lstatSync(candidate);
        if (info.isSymbolicLink()) return next();
        const file = fs.realpathSync(candidate);
        if (!containsPath(root, file)) return next();
        fs.stat(file, (error, stat) => {
          if (error || !stat.isFile()) return next();
          response.setHeader(
            "Content-Type",
            CONTENT_TYPES[path.extname(file)] ?? "application/octet-stream",
          );
          fs.createReadStream(file).pipe(response);
        });
      });
    },
    writeBundle() {
      assertNoSymlinks(root);
      fs.cpSync(root, outputDir, { recursive: true, force: true });
    },
  };
}
