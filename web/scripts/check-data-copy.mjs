// Fails when the built site's showcase files differ from the committed ones (FR-016).
import { createHash } from "node:crypto";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";

// The published files, or the tests' fixed ones in a test build (vite.config.ts).
const name = process.env.TEST_DATA === "1" ? "shared/test-cases/showcase/" : "site-data/showcase/";
const source = fileURLToPath(new URL(`../../${name}`, import.meta.url));
const built = fileURLToPath(new URL("../dist/data/showcase/", import.meta.url));

function files(dir) {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    return statSync(path).isDirectory() ? files(path) : [path];
  });
}
const sha = (path) => createHash("sha256").update(readFileSync(path)).digest("hex");

const problems = [];
const sourceFiles = files(source).map((p) => relative(source, p));
for (const file of sourceFiles) {
  try {
    if (sha(join(source, file)) !== sha(join(built, file))) problems.push(`${file}: differs`);
  } catch {
    problems.push(`${file}: missing from dist/data/showcase/`);
  }
}
const extra = files(built)
  .map((p) => relative(built, p))
  .filter((f) => !sourceFiles.includes(f));
for (const file of extra) problems.push(`${file}: not in ${name}`);

// The /check address's shell is the app's own (specs/007-route-search research R7).
const dist = fileURLToPath(new URL("../dist/", import.meta.url));
try {
  if (sha(join(dist, "check", "index.html")) !== sha(join(dist, "index.html"))) {
    problems.push("check/index.html: differs from index.html");
  }
} catch {
  problems.push("check/index.html: missing from dist/");
}

if (problems.length > 0) {
  console.error(`check-data-copy: ${problems.length} problem(s)\n  ${problems.join("\n  ")}`);
  process.exit(1);
}
console.log(`check-data-copy: ${sourceFiles.length} files identical to ${name}`);
