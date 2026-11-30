# Requirement and verification checklist

## Learner experience

- [x] Registration, sign-in, sign-out, onboarding and editable study preferences.
- [x] Python fundamentals catalog with eight topics, 80 items, prerequisite links and server-side keys.
- [x] Daily quests fit the remaining estimated-minute budget and explain their format and priority.
- [x] Due quests open a playable game. Standardized delayed recall checks remain available from the Memory lab.
- [x] Memory Match, Recall Rush, Fill the Gap and prerequisite-gated Sequence Master are available through the same session contract.
- [x] Independent initial and delayed checks, optional hints after the first attempt, scoring, feedback and safe retries.
- [x] Memory map, interactive forgetting curve, next review, heuristic uncertainty, practice time, delayed recall trend, mastery, XP, achievements and streaks.
- [x] Keyboard-compatible controls, programmatic labels, no mandatory timer, high-contrast and reduced-motion options, and responsive navigation.
- [x] Two labeled synthetic learner profiles and a seven-minute demo guide.

## Software and evidence

- [x] React, TypeScript, Tailwind, Recharts, FastAPI, SQLAlchemy, PostgreSQL and Alembic.
- [x] Authenticated ownership, request validation, Argon2id, rate limiting, immutable attempt records, deduplicated rewards and cascade deletion.
- [x] Versioned exponential Python-domain prior with cold-start defaults, evidence updates and a separate mastery policy.
- [x] Reproducible public data preparation, split IDs, four prediction baselines, learner holdout, calibration, clustered confidence interval and learner-effect ablation.
- [x] Equal-budget simulation with fixed intervals, SM-2, adaptive threshold, uncertainty and mastery-gate ablation.
- [x] Docker configuration, environment example, locked frontend dependencies, CI definition and local run instructions.
- [x] API and schema documentation, model card, research report, printable poster, screenshots and contribution matrix.

## Executed checks

| Check | Outcome |
| --- | --- |
| Backend, policy and research suite on SQLite | 15 passed |
| Same suite against local PostgreSQL 18.4 | 15 passed |
| Frontend unit suite | 3 passed |
| TypeScript check and production Vite build | Passed |
| Chromium learner workflow and synthetic profile scenarios | 2 passed, including a 390 px viewport |
| Dataset and benchmark | Official MD5 matched. Reproduction processed 12,854,226 source rows and returned 17,545 future held-out events |
| Scheduler simulation | Reproduced all 45 result rows from 30 common seeds |
| Desktop and mobile capture | Screenshots in `docs/screenshots` |

The backend suite covers risk monotonicity, probability and interval bounds, prerequisite and budget restrictions, delayed mastery promotion, recovery, credential validation, server-controlled scoring across supported formats, idempotent concurrency, hint exclusion and personal data deletion. The Chromium tests exercise account creation through a played round and baseline check, confirm a synthetic learner is offered a playable game, compare synthetic curves, and confirm the mobile page has no horizontal overflow on Progress.

## Items that require external review or infrastructure

- [ ] Run the supplied Compose stack on a host with Docker. The development API, PostgreSQL integration tests and production frontend build were verified independently. Docker was unavailable on the development machine.
- [ ] Have an instructor review the authored Python content.
- [ ] Fit and validate the recall model on programming-domain learner data before making transfer claims. The live estimator uses the documented Python prior.
- [ ] Obtain supervisor approval and informed consent before running the optional controlled pilot. Game-routing effects remain an open question.

Optional Bug Hunter, Knowledge Boss, Bayesian inference, FSRS and the backup recording remain future scope.
