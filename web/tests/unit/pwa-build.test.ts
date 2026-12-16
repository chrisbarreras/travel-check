// The build steps of the installable app (specs/009 data-model.md, SavedFile; research R3, R7).
import { createHash } from "node:crypto";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { ANDROID_PACKAGE, assetLinks, dataVersion, savedFiles } from "../../build/pwa";

let dir: string;
const write = (file: string, text: string) => {
  mkdirSync(dirname(join(dir, file)), { recursive: true });
  writeFileSync(join(dir, file), text);
};
beforeEach(() => {
  dir = mkdtempSync(join(tmpdir(), "pwa-"));
});
afterEach(() => {
  rmSync(dir, { recursive: true });
});

describe("savedFiles", () => {
  it("lists the page, its files and the data, each with its checksum", () => {
    const files = [
      "index.html",
      "assets/index-abc.js",
      "assets/inter-latin-wght-normal-x.woff2",
      "data/showcase/routes/LIT-LGA.json",
      "basemap-style.json",
      "manifest.webmanifest",
      "icons/icon-192.png",
    ];
    for (const f of files) write(f, f);
    for (const f of [
      "sw.js",
      "check/index.html",
      ".well-known/assetlinks.json",
      "assets/inter-latin-ext-wght-normal-x.woff2",
      "assets/inter-greek-wght-normal-x.woff2",
    ])
      write(f, f);
    const saved = savedFiles(dir, "v1");
    expect(saved.map((f) => [f.url, f.immutable])).toEqual([
      ["assets/index-abc.js", true],
      ["assets/inter-latin-wght-normal-x.woff2", true],
      ["basemap-style.json", false],
      ["data/showcase/routes/LIT-LGA.json?v=v1", true],
      ["icons/icon-192.png", false],
      ["index.html", false],
      ["manifest.webmanifest", false],
    ]);
    expect(saved[5]?.integrity).toBe(
      `sha256-${createHash("sha256").update("index.html").digest("base64")}`,
    );
  });
});

describe("dataVersion", () => {
  it("changes with a file's content and with its name, and only then", () => {
    write("a.json", "1");
    const first = dataVersion(dir);
    expect(first).toMatch(/^[0-9a-f]{12}$/);
    expect(dataVersion(dir)).toBe(first);
    write("a.json", "2");
    const second = dataVersion(dir);
    write("a.json", "1");
    write("b.json", "");
    expect(new Set([first, second, dataVersion(dir)]).size).toBe(3);
  });
});

describe("assetLinks", () => {
  const print = Array.from({ length: 32 }, (_, i) => i.toString(16).padStart(2, "0")).join(":");

  it("names the package and every fingerprint", () => {
    expect(assetLinks(`${print}, ${print.toUpperCase()}`)).toEqual([
      {
        relation: ["delegate_permission/common.handle_all_urls"],
        target: {
          namespace: "android_app",
          package_name: ANDROID_PACKAGE,
          sha256_cert_fingerprints: [print.toUpperCase(), print.toUpperCase()],
        },
      },
    ]);
  });

  it.each(["abc", print.slice(3), `${print}:00`, print.replaceAll(":", "")])(
    "refuses %s",
    (bad) => {
      expect(() => assetLinks(bad)).toThrow("not a SHA-256 fingerprint");
    },
  );
});
