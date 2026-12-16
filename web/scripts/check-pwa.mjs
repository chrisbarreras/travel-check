// Fails when the built site's app description, icons or offline copy are wrong
// (specs/009-installable-app contracts/worker.md, research R3 and R6).
import { createHash } from "node:crypto";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

/** The files of the offline copy, as the built worker lists them. */
export function offlineFiles(dist) {
  const source = readFileSync(join(dist, "sw.js"), "utf8");
  return [
    ...source.matchAll(
      /\{url:[`"']([^`"']+)[`"'],integrity:[`"']([^`"']+)[`"'],immutable:(!0|!1|true|false)\}/g,
    ),
  ].map(([, url, integrity]) => ({ url, integrity }));
}

/** Width and height from a PNG's header. */
function pngSize(path) {
  const bytes = readFileSync(path);
  return `${String(bytes.readUInt32BE(16))}x${String(bytes.readUInt32BE(20))}`;
}

/** The Google Play ownership file: there with these fingerprints, or not at all (FR-015). */
function checkOwnership(dist, certs) {
  const path = join(dist, ".well-known", "assetlinks.json");
  const wanted = certs
    .split(",")
    .map((c) => c.trim().toUpperCase())
    .filter((c) => c !== "");
  if (wanted.length === 0)
    return existsSync(path) ? ["assetlinks.json: there without ANDROID_CERT_SHA256"] : [];
  if (!existsSync(path)) return ["assetlinks.json: missing, with ANDROID_CERT_SHA256 set"];
  const { target } = JSON.parse(readFileSync(path, "utf8"))[0];
  return target.package_name === "codes.barreras.travelcheck" &&
    target.sha256_cert_fingerprints.join() === wanted.join()
    ? []
    : ["assetlinks.json: wrong package or fingerprints"];
}

function check(dist, offline, certs) {
  const problems = checkOwnership(dist, certs);
  const manifest = JSON.parse(readFileSync(join(dist, "manifest.webmanifest"), "utf8"));
  const html = readFileSync(join(dist, "index.html"), "utf8");

  for (const key of ["name", "short_name", "description", "start_url", "scope", "display"]) {
    if (!manifest[key]) problems.push(`manifest: no ${key}`);
  }
  // Browsers read an id against the host, not the manifest: "./" would name the host's root
  // (review round 1). Without one, the start address identifies the app.
  if (manifest.id !== undefined) problems.push("manifest: leave out id");
  // Relative addresses work at the present address and at the root of a domain.
  for (const url of [manifest.start_url, manifest.scope, ...manifest.icons.map((i) => i.src)]) {
    if (/^(\/|[a-z]+:)/.test(url)) problems.push(`manifest: ${url} is not relative`);
  }
  for (const icon of manifest.icons) {
    const path = join(dist, icon.src);
    if (!existsSync(path)) problems.push(`manifest: ${icon.src} does not exist`);
    else if (icon.type === "image/png" && pngSize(path) !== icon.sizes)
      problems.push(`manifest: ${icon.src} is ${pngSize(path)}, not ${icon.sizes}`);
  }
  const has = (size, purpose) =>
    manifest.icons.some((i) => i.sizes === size && (i.purpose ?? "any") === purpose);
  if (!has("192x192", "any") || !has("512x512", "any") || !has("512x512", "maskable"))
    problems.push("manifest: needs 192 and 512 px icons and a maskable one");
  if (pngSize(join(dist, "icons/apple-touch-icon.png")) !== "180x180")
    problems.push("apple-touch-icon is not 180x180");
  for (const file of ["manifest.webmanifest", "icons/icon.svg", "icons/apple-touch-icon.png"])
    if (!new RegExp(`<link [^>]*href="[^"]*${file}"`).test(html))
      problems.push(`index.html: no link to ${file}`);

  const share = manifest.share_target;
  if (share?.method !== "POST" || share.action !== "./share" || share.params.files)
    problems.push("manifest: the share entry must be a POST to ./share, without files");
  const files = offlineFiles(dist);
  if (!offline) {
    if (files.length > 0) problems.push("sw.js: OFFLINE_COPY=off, but it saves files");
    return { problems, files };
  }
  for (const f of files) {
    const path = join(dist, f.url.replace(/\?.*/, ""));
    const sha = existsSync(path)
      ? `sha256-${createHash("sha256").update(readFileSync(path)).digest("base64")}`
      : "missing";
    if (sha !== f.integrity) problems.push(`sw.js: ${f.url} is not the built file`);
  }
  const listed = new Set(files.map((f) => f.url.replace(/\?.*/, "")));
  const all = (dir) =>
    readdirSync(join(dist, dir), { withFileTypes: true }).flatMap((e) =>
      e.isDirectory() ? all(`${dir}/${e.name}`) : [`${dir}/${e.name}`],
    );
  const needed = [
    "index.html",
    "basemap-style.json",
    ...all("data"),
    ...all("assets").filter((f) => /\.(js|css)$/.test(f) || /-latin-wght-/.test(f)),
  ];
  for (const file of needed) if (!listed.has(file)) problems.push(`sw.js: ${file} is not saved`);
  return { problems, files };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const dist = fileURLToPath(new URL("../dist/", import.meta.url));
  const { problems, files } = check(
    dist,
    process.env.OFFLINE_COPY !== "off",
    process.env.ANDROID_CERT_SHA256 ?? "",
  );
  if (problems.length > 0) {
    console.error(`check-pwa:\n  ${problems.join("\n  ")}`);
    process.exit(1);
  }
  console.log(`check-pwa: app description and icons correct; ${String(files.length)} files saved`);
}
