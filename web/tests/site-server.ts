// A small web server for the tests of the offline copy and sharing (specs/009): it serves the
// built site at the build's base address, records every request with its body, and can change
// or damage a file, so a test can stand in for a new version, a broken file or a failing host.
// Nothing it sends may be cached, so the browser's own cache cannot hide a missing copy, unless
// a test asks for the ten minutes that GitHub Pages allows.
// Playwright's own request hooks do not see what a service worker handles.
import { createHash } from "node:crypto";
import { createServer, type IncomingMessage } from "node:http";
import { existsSync, readFileSync, statSync } from "node:fs";
import type { AddressInfo } from "node:net";
import { extname, join } from "node:path";
import { expect, type Page } from "@playwright/test";
import { bundleWorker, savedFiles } from "../build/pwa.ts";

const DIST = join(process.cwd(), "dist");
const API = join(process.cwd(), "tests", "fixtures", "api");
const BASE = process.env.PREVIEW_BASE ?? "/";
const TYPES: Record<string, string> = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript",
  ".css": "text/css",
  ".json": "application/json",
  ".webmanifest": "application/manifest+json",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".woff2": "font/woff2",
};

export interface SiteServer {
  /** The site's address, ending in "/". */
  url: string;
  /** Every request: "GET /path?query", and its body. */
  requests: { line: string; body: string }[];
  /** Replaces a built file's content, for example a new version of the page. */
  replace: (file: string, change: (content: string) => string) => void;
  /** Publishes another build: another data version, script name and worker; the old script is gone. */
  deploy: (dataVersion: string) => Promise<void>;
  /** Answers page openings with this: a status, or no answer at all. With `all`, every file. */
  pages: { answer: "normal" | "silent" | 503 | "moved"; all?: boolean };
  /** The site's files' Cache-Control: GitHub Pages sends "max-age=600". */
  caching: { control: string };
  close: () => Promise<void>;
}

async function bodyOf(request: IncomingMessage): Promise<string> {
  const chunks: Buffer[] = [];
  for await (const chunk of request) chunks.push(chunk as Buffer);
  return Buffer.concat(chunks).toString("utf8");
}

export async function startSite(): Promise<SiteServer> {
  const replaced = new Map<string, string>();
  const gone = new Set<string>();
  const requests: SiteServer["requests"] = [];
  const pages: SiteServer["pages"] = { answer: "normal" };
  const caching = { control: "no-store" };

  const server = createServer((request, response) => {
    void (async () => {
      const url = new URL(request.url ?? "/", "http://127.0.0.1");
      requests.push({
        line: `${request.method ?? ""} ${url.pathname}${url.search}`,
        body: await bodyOf(request),
      });
      const send = (
        status: number,
        content: string | Buffer,
        type = "text/plain",
        control = "no-store",
      ) => {
        response.writeHead(status, { "Content-Type": type, "Cache-Control": control });
        response.end(content);
      };
      if (url.pathname === "/api/v1/lookup") {
        const file = join(API, "lookup", `${url.searchParams.get("flights") ?? ""}.json`);
        if (existsSync(file)) send(200, readFileSync(file), TYPES[".json"]);
        else send(503, "");
        return;
      }
      if (request.method !== "GET") {
        send(405, "method not allowed"); // as GitHub Pages answers
        return;
      }
      if (!url.pathname.startsWith(BASE)) {
        send(404, "not found");
        return;
      }
      let file = url.pathname.slice(BASE.length);
      const page = file === "" || file === "check" || file === "check/";
      if (page) file = file === "" ? "index.html" : "check/index.html";
      const affected = page || pages.all === true;
      if (affected && pages.answer === "silent") return;
      if (page && pages.answer === "moved") {
        // Another origin, as GitHub Pages redirects to a custom domain.
        const { port } = server.address() as AddressInfo;
        response.writeHead(301, { Location: `http://localhost:${String(port)}/api` });
        response.end();
        return;
      }
      if (affected && pages.answer === 503) {
        send(503, "down");
        return;
      }
      const path = join(DIST, file);
      const made = replaced.get(file);
      if (
        gone.has(file) ||
        (made === undefined && !(existsSync(path) && statSync(path).isFile()))
      ) {
        send(404, "not found");
        return;
      }
      send(200, made ?? readFileSync(path), TYPES[extname(file)], caching.control);
    })();
  });
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  const { port } = server.address() as AddressInfo;
  return {
    url: `http://127.0.0.1:${String(port)}${BASE}`,
    requests,
    replace: (file, change) => {
      replaced.set(file, change(readFileSync(join(DIST, file), "utf8")));
    },
    deploy: async (dataVersion) => {
      const files = savedFiles(DIST, "old");
      const script = files.find((f) => /^assets\/index-.*\.js$/.test(f.url))?.url ?? "";
      const renamed = script.replace(".js", `-${dataVersion}.js`);
      const read = (file: string) => readFileSync(join(DIST, file), "utf8");
      const old = /data\/showcase\/index\.json\?v=([0-9a-f]{12})/.exec(read("sw.js"))?.[1] ?? "";
      const made: Record<string, string> = {
        [renamed]: read(script).replaceAll(old, dataVersion),
        "index.html": read("index.html").replaceAll(script, renamed),
      };
      const sha = (content: string) =>
        `sha256-${createHash("sha256").update(content).digest("base64")}`;
      const list = savedFiles(DIST, dataVersion).map((f) => {
        const url = f.url === script ? renamed : f.url;
        return { ...f, url, integrity: made[url] === undefined ? f.integrity : sha(made[url]) };
      });
      for (const [file, content] of Object.entries(made)) replaced.set(file, content);
      replaced.set("check/index.html", made["index.html"] ?? "");
      replaced.set(
        "sw.js",
        await bundleWorker("index.ts", {
          __BUILD__: JSON.stringify(dataVersion),
          __SAVED_FILES__: JSON.stringify(list),
        }),
      );
      gone.add(script);
    },
    pages,
    caching,
    close: () =>
      new Promise((resolve) => {
        server.closeAllConnections();
        server.close(() => {
          resolve();
        });
      }),
  };
}

/**
 * Waits until the offline copy is saved and the browser hands page openings to the worker.
 * For up to about a second after the first visit's install, Chromium still answers openings
 * itself (seen under load: the worker got no event), so this reloads until the page reports
 * that it came through the worker.
 */
export async function untilSaved(page: Page, timeout = 15_000): Promise<void> {
  // Polled from here: waitForFunction does not wait for an async check (it sees a promise).
  await expect
    .poll(
      () =>
        page.evaluate(async () => {
          if (navigator.serviceWorker.controller?.state !== "activated") return false;
          const names = (await caches.keys()).filter((n) => n.startsWith("travel-check-copy-"));
          const pages = await Promise.all(
            names.map(async (n) =>
              (await (await caches.open(n)).keys()).some((r) => r.url.endsWith("/index.html")),
            ),
          );
          return pages.includes(true);
        }),
      { timeout },
    )
    .toBe(true);
  await expect(async () => {
    await page.reload();
    const through = await page.evaluate(
      () =>
        (performance.getEntriesByType("navigation")[0] as PerformanceNavigationTiming).workerStart,
    );
    expect(through).toBeGreaterThan(0);
  }).toPass({ timeout });
}
