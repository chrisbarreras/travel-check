# Contract: Commands and CI checks

All commands run from `web/`. Each exits non-zero on failure. CI runs exactly these commands (FR-026).

## Commands

| Command | What it does | Fails when |
|---|---|---|
| `npm run gen` | Compiles the standalone validators from `../shared/schemas/showcase.schema.json` into `src/data/generated/` | The schema is missing or invalid |
| `npm run format:check` | Prettier check | A file is not formatted |
| `npm run lint` | ESLint | Any error. Warnings count as errors |
| `npm run typecheck` | `tsc --noEmit` (strict) | Any type error |
| `npm test` | Vitest: unit and component tests | Any failing test |
| `npm run build` | Production build to `dist/`, including the showcase data copied unchanged | A build error, or a copied file whose checksum differs from the source |
| `TEST_DATA=1 npm run build` | The same build with the tests' fixed examples (`shared/test-cases/showcase/`) instead of the published data (feature 011, D53). `test:browser` needs this build | as above |
| `npm run size` | size-limit on `dist/assets/*.js`; the data-size check on the files the first view loads | JS above 150 KB gzip, or first-view data above 150 KB gzip |
| `npm run test:browser` | Playwright projects `e2e`, `visual`, `a11y` and `keyboard` against `vite preview` of `dist/`, built with `TEST_DATA=1` | Any failure. Skips the `visual` project, with a warning, outside the pinned container |
| `npx playwright test --project=published` | The published examples in the browser: needs the build without `TEST_DATA` | Any failure |
| `npm run test:browser:docker` | The same, inside the pinned Playwright image, for local use | as above |
| `npm run test:visual:update` | Rewrites the reference images, inside the pinned image only | never in CI |
| `npm run lighthouse` | Lighthouse CI: 3 runs, mobile preset, against `dist/` on a local server | performance below 0.90, accessibility below 1.00, LCP above 2,500 ms, or CLS above 0.1 (median) |
| `npm run smoke -- <url>` | Playwright smoke check of a deployed URL. It uses the network and is not part of the test suite | The page fails to load, or the landing figures differ from the data in `dist/` |

## CI (`.github/workflows/web.yml`)

The workflow runs on every push and every pull request, with no path filters.

| Job (status-check name) | Runs | Required for merge |
|---|---|---|
| `web-checks` | `npm ci`, `gen`, `format:check`, `lint`, `typecheck`, `test`, `build`, `size` | yes |
| `web-browser` | The build with `TEST_DATA=1` and `test:browser`, then the published build and the `published` project, in the pinned Playwright container. Reports and diffs are uploaded on failure | yes |
| `web-lighthouse` | The build with `TEST_DATA=1`, `lighthouse`. Reports are uploaded as artifacts | yes |
| `web-deploy` | Push to `main` only, after the three jobs above: build with the production base path and `TEST_DATA=1`, run the `e2e` project against it at `/travel-check/`, build again with the published data, run the `published` project, upload the Pages artifact, deploy, then `smoke` on the deployed URL | no; it runs after merge |
| `checks` (pipeline workflow) | existing, unchanged | yes |

Web job names are prefixed with `web-`, because GitHub matches required checks by job name and the pipeline's job is already called `checks`.

## Reference images

- Committed in `web/tests/visual/__screenshots__/`, one per page state and width.
- Changed only by `npm run test:visual:update` in the pinned image, and reviewed as image diffs in the pull request (constitution, Principle II).
- When showcase data changes the numbers on screen, the images are updated in the same pull request.
