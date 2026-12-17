# shared/test-cases

Test cases shared by the pipeline (Python) and the explorer (TypeScript), so a calculation that runs in both gives the same results (constitution, Principle II). Each file lists inputs and hand-computed expected outputs; edit only deliberately, with a review.

`showcase/` is different: a fixed copy of published example files (July 2024 to June 2025), which the API's and the site's tests use so that a data refresh does not change them. It is never published. What is published, in `site-data/showcase/`, has its own checks that name no trip (`web/tests/unit/published-data.test.ts`, `web/tests/published/`). Replace the copy only when the file format changes.
