// A small web server for the tests of the offline copy and sharing (specs/009): it serves the
// built site at the build's base address, records every request with its body, and can change
// or damage a file, so a test can stand in for a new version, a broken file or a failing host.
// Playwright's own request hooks do not see what a service worker handles.
import { createServer, type IncomingMessage } from "node:http";
import { existsSync, readFileSync, statSync } from "node:fs";
import type { AddressInfo } from "node:net";
import { extname, join } from "node:path";
import { expect, type Page } from "@playwright/test";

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
  /** Answers page openings with this: a status, or no answer at all. */
  pages: { answer: "normal" | "silent" | 503 };
  close: () => Promise<void>;
}

async function bodyOf(request: IncomingMessage): Promise<string> {
  const chunks: Buffer[] = [];
  for await (const chunk of request) chunks.push(chunk as Buffer);
  return Buffer.concat(chunks).toString("utf8");
}

export async function startSite(): Promise<SiteServer> {
  const replaced = new Map<string, string>();
  const requests: SiteServer["requests"] = [];
  const pages: SiteServer["pages"] = { answer: "normal" };

  const server = createServer((request, response) => {
    void (async () => {
      const url = new URL(request.url ?? "/", "http://127.0.0.1");
      requests.push({
        line: `${request.method ?? ""} ${url.pathname}${url.search}`,
        body: await bodyOf(request),
      });
      const send = (status: number, content: string | Buffer, type = "text/plain") => {
        response.writeHead(status, { "Content-Type": type, "Cache-Control": "max-age=600" });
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
      if (page && pages.answer === "silent") return;
      if (page && pages.answer === 503) {
        send(503, "down");
        return;
      }
      const path = join(DIST, file);
      if (!existsSync(path) || !statSync(path).isFile()) {
        send(404, "not found");
        return;
      }
      send(200, replaced.get(file) ?? readFileSync(path), TYPES[extname(file)]);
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
    pages,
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
  await page.waitForFunction(
    async () =>
      navigator.serviceWorker.controller?.state === "activated" &&
      (await caches.keys()).some((n) => n.startsWith("travel-check-copy-")),
    undefined,
    { timeout },
  );
  await expect(async () => {
    await page.reload();
    const through = await page.evaluate(
      () =>
        (performance.getEntriesByType("navigation")[0] as PerformanceNavigationTiming).workerStart,
    );
    expect(through).toBeGreaterThan(0);
  }).toPass({ timeout });
}
