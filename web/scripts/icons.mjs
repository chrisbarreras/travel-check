// Draws the app icons from one picture and writes them to public/icons/ (specs/009 research R6).
// Run by hand after a change to the picture: `node scripts/icons.mjs`. The results are committed.
import { mkdirSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const out = fileURLToPath(new URL("../public/icons/", import.meta.url));

// Two flights that meet at a hub: the accent color and white (docs/design.md, Color). The
// drawing stays inside the middle 80%, the part no phone cuts away.
const drawing = `<g transform="translate(0 16)">
  <g fill="none" stroke="#fff" stroke-width="26" stroke-linecap="round">
    <path d="M128 330 Q 168 196 256 232"/>
    <path d="M256 232 Q 344 268 384 150"/>
  </g>
  <circle cx="128" cy="330" r="30" fill="#fff"/>
  <circle cx="384" cy="150" r="30" fill="#fff"/>
  <circle cx="256" cy="232" r="46" fill="#fff"/>
  <circle cx="256" cy="232" r="22" fill="#1C56C2"/></g>`;
const svg = (radius) =>
  `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><rect width="512" height="512" rx="${String(radius)}" fill="#1C56C2"/>${drawing}</svg>`;

mkdirSync(out, { recursive: true });
writeFileSync(`${out}icon.svg`, `${svg(104)}\n`);

const browser = await chromium.launch();
for (const [name, size, radius] of [
  ["icon-192", 192, 104],
  ["icon-512", 512, 104],
  // Phones cut these to their own shape, so the color fills the square.
  ["icon-maskable-512", 512, 0],
  ["apple-touch-icon", 180, 0],
]) {
  const page = await browser.newPage({ viewport: { width: size, height: size } });
  await page.setContent(`<style>body{margin:0}svg{display:block}</style>${svg(radius)}`);
  await page.screenshot({ path: `${out}${name}.png`, omitBackground: true });
}
await browser.close();
