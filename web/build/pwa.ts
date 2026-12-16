// Build steps of the installable app (specs/009-installable-app research R1, R3, R7, R8). They
// run after every other step, because the saved list describes the finished files.
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { build, type Plugin } from "vite";
import type { SavedFile } from "../src/sw/worker";

/** The Google Play package's name, fixed once it is published (docs/app-release.md). */
export const ANDROID_PACKAGE = "codes.barreras.travelcheck";

/** Every file below `dir`, as sorted "/"-separated relative paths. */
export function listFiles(dir: string, prefix = ""): string[] {
  return readdirSync(join(dir, prefix), { withFileTypes: true })
    .flatMap((e) =>
      e.isDirectory() ? listFiles(dir, `${prefix}${e.name}/`) : [`${prefix}${e.name}`],
    )
    .sort();
}

/** Names the content of the showcase files: part of every data file's address (R3). */
export function dataVersion(dir: string): string {
  const hash = createHash("sha256");
  for (const file of listFiles(dir))
    hash
      .update(file)
      .update("\0")
      .update(readFileSync(join(dir, file)));
  return hash.digest("hex").slice(0, 12);
}

/** Built files that are not part of the offline copy. */
function left(file: string): boolean {
  return (
    file === "sw.js" ||
    file === "check/index.html" || // the same page as index.html
    file.startsWith(".") ||
    // Other alphabets' fonts: the site's text is Latin.
    (file.endsWith(".woff2") && !file.includes("-latin-wght-"))
  );
}

/** The offline copy of a finished build (data-model.md, SavedFile). */
export function savedFiles(outDir: string, version: string): SavedFile[] {
  return listFiles(outDir)
    .filter((file) => !left(file))
    .map((file) => {
      const data = file.startsWith("data/");
      return {
        url: data ? `${file}?v=${version}` : file,
        integrity: `sha256-${createHash("sha256")
          .update(readFileSync(join(outDir, file)))
          .digest("base64")}`,
        immutable: data || file.startsWith("assets/"),
      };
    });
}

/** The Google Play ownership file for comma-separated SHA-256 fingerprints. */
export function assetLinks(fingerprints: string): unknown[] {
  const list = fingerprints
    .split(",")
    .map((f) => f.trim().toUpperCase())
    .filter((f) => f !== "");
  for (const f of list) {
    if (!/^([0-9A-F]{2}:){31}[0-9A-F]{2}$/.test(f)) {
      throw new Error(
        `ANDROID_CERT_SHA256: "${f}" is not a SHA-256 fingerprint (AA:BB:… 32 pairs)`,
      );
    }
  }
  return [
    {
      relation: ["delegate_permission/common.handle_all_urls"],
      target: {
        namespace: "android_app",
        package_name: ANDROID_PACKAGE,
        sha256_cert_fingerprints: list,
      },
    },
  ];
}

/** One of src/sw/'s entries as a classic script, with its constants filled in. */
export async function bundleWorker(
  entry: "index.ts" | "remove.ts",
  define: Record<string, string> = {},
): Promise<string> {
  const result = await build({
    configFile: false,
    publicDir: false,
    logLevel: "warn",
    define,
    build: {
      write: false,
      target: "es2022",
      lib: {
        entry: fileURLToPath(new URL(`../src/sw/${entry}`, import.meta.url)),
        formats: ["iife"],
        name: "travelCheckWorker",
        fileName: () => "sw.js",
      },
    },
  });
  const outputs = (Array.isArray(result) ? result : [result]).flatMap((r) =>
    "output" in r ? r.output : [],
  );
  const [chunk] = outputs;
  if (outputs.length !== 1 || chunk?.type !== "chunk") {
    throw new Error(`the service worker must be one file: ${entry}`);
  }
  return chunk.code;
}

export interface PwaOptions {
  version: string;
  /** False with OFFLINE_COPY=off: sw.js removes the offline part (FR-019). */
  offline: boolean;
  /** ANDROID_CERT_SHA256; empty for no ownership file. */
  androidCerts: string;
}

export function pwa({ version, offline, androidCerts }: PwaOptions): Plugin {
  let outDir = "dist";
  return {
    name: "pwa",
    apply: "build",
    enforce: "post",
    configResolved(config) {
      outDir = join(config.root, config.build.outDir);
    },
    closeBundle: {
      order: "post",
      sequential: true,
      async handler() {
        if (!offline) {
          // Without the worker a shared text would go to the host, so it is not offered.
          const path = join(outDir, "manifest.webmanifest");
          const manifest = JSON.parse(readFileSync(path, "utf8")) as Record<string, unknown>;
          delete manifest.share_target;
          writeFileSync(path, `${JSON.stringify(manifest, null, 2)}\n`);
        }
        const files = savedFiles(outDir, version);
        const name = createHash("sha256").update(JSON.stringify(files)).digest("hex").slice(0, 12);
        writeFileSync(
          join(outDir, "sw.js"),
          await bundleWorker(offline ? "index.ts" : "remove.ts", {
            __BUILD__: JSON.stringify(name),
            __SAVED_FILES__: JSON.stringify(files),
          }),
        );
        if (androidCerts.trim() !== "") {
          const dir = join(outDir, ".well-known");
          if (!existsSync(dir)) mkdirSync(dir);
          writeFileSync(
            join(dir, "assetlinks.json"),
            `${JSON.stringify(assetLinks(androidCerts), null, 2)}\n`,
          );
        }
      },
    },
  };
}
