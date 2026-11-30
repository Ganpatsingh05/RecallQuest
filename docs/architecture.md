# Architecture and API

RecallQuest runs a same-origin React client and FastAPI application, with PostgreSQL for the Docker deployment and SQLite for lightweight local development. Research training is an offline process. Gameplay writes immutable first-attempt and retry records, with state and XP updated in the same transaction.

```mermaid
sequenceDiagram
    actor Learner
    participant React
    participant API as FastAPI
    participant Policy
    participant DB as PostgreSQL
    Learner->>React: Open today's plan
    React->>API: GET /api/quests/today
    API->>DB: Load catalog, today's budget use, learner state
    API->>Policy: Rank due and eligible practice
    Policy-->>React: Quests with level and explanation
    React->>API: POST /api/sessions
    API->>DB: Store recommendation and private answer key
    API-->>React: Return prompt and allowed choices
    React->>API: POST attempt with idempotency key
    API->>DB: Lock learner and session
    API->>Policy: Update from scored evidence
    API->>DB: Commit event, state and reward
    API-->>React: Return feedback and next review
```

## API routes

All routes are under `/api`. OpenAPI is at `/api/openapi.json` and Swagger UI is at `/api/docs`.

| Method and path | Behavior |
| --- | --- |
| GET `/config`, `/health` | Demo availability and database connectivity |
| POST `/auth/register`, `/auth/login`, `/auth/logout` | Create account, issue session cookie, revoke cookie |
| GET, PATCH, DELETE `/me` | Profile, replace validated settings, cascade-delete learner data |
| GET `/subjects`, `/topics`, `/items` | Browse public content metadata within an authenticated session |
| GET `/quests/today` | Ordered quests, planned cost and used budget |
| POST `/sessions` | Open or resume an eligible quest with `item_id` |
| POST `/diagnostics` | Start a `baseline` or `delayed` unaided check |
| GET `/sessions/{id}` | Read an owned session’s prompt and status |
| POST `/sessions/{id}/attempts` | Submit `answer` as a string array with `stage` and a UUID `idempotency_key` |
| POST `/sessions/{id}/hint` | Reveal a cue after an incorrect first attempt |
| POST `/sessions/{id}/finish` | Close an optional retry and reveal the worked answer |
| GET `/items/{id}/curve` | Estimated recall, half-life, uncertainty band, review history and due time |
| GET `/analytics`, `/research` | Personal study progress and aggregate offline results |

Client validation assists the learner. Server validation enforces answer length, prompt choices, distinct options, ownership and session status. Missing or inaccessible sessions return 404, invalid answers return 422, and attempts that cannot be applied to current state return 409. Identical requests with the same idempotency key replay the stored outcome. A competing payload with the same key returns 409.

## Schema

| Table | Keys and purpose |
| --- | --- |
| `users` | UUID, unique normalized email, Argon2id hash and JSON preferences |
| `logins` | Hashed opaque token, learner foreign key and expiry |
| `rate_buckets` | Hashed rate-limit key, expiry and count |
| `topics`, `items` | Ordered prerequisite graph and versioned lesson content, variants and private keys |
| `recommendations` | Learner, item, timestamp, budget and decision snapshot |
| `sessions` | Learner, item, recommendation, prompt, answer snapshot and state |
| `review_events` | Immutable attempt UUID, unique session/stage, item, evidence, latency and policy version |
| `learner_item_state` | Learner/item primary key, last exposure, due timestamp, half-life, uncertainty, mastery and recovery |
| `rewards` | One XP ledger entry per qualifying review event |
| `experiment_assignments` | Pilot schema for pseudonymous ID, condition and consent state |

PostgreSQL locks the learner row before session writes, then locks the owned session row. This serializes the budget and review update within a user, while different users can make progress in parallel. SQLite takes a database-wide write reservation for request transactions. Unique keys enforce event deduplication at the database boundary. Deleting a learner cascades through their records. Content is retained.

## Learning policy

The Python-domain service uses an exponential memory curve with a two-day initial half-life. First, unaided text and sequence attempts adjust half-life using a history-based estimate shrunk toward a population prior. Recognition and retries do not supply unaided evidence. An introductory match is followed by an optional single baseline check. The baseline records an immediate result while leaving the learner’s retention estimate unchanged. The delayed check requires at least 48 hours without a recorded review on that concept.

The scheduler prioritizes recall risk, heuristic uncertainty, concept importance, overdue status and estimated game duration. It reserves room for reviews before adding most unseen content and requires a prerequisite topic to have at least one level-two concept before introducing dependent topics. Sequence Master requires suitable content, high current recall and level-four mastery. Mastery advances from unassisted evidence across multiple days and can be reassessed after repeated delayed failures. Earned XP is independent of mastery. Challenge recovery can occur sooner after repeated misses. Daily budget accounting uses UTC and estimated game minutes.

## Privacy and deployment

Passwords are hashed and tokens are stored as SHA-256 digests of randomly generated 256-bit values. Authentication uses an HttpOnly, SameSite Strict cookie with a seven-day lifetime. Secure cookies require HTTPS. The default Compose deployment binds the frontend to loopback. Its API and database stay on the Compose network. Configure trusted forwarding and enforce request limits at the reverse proxy before using public hosting. Authentication endpoints have database-backed throttling.

User history is retained until account deletion. Production retention and consent policies should be reviewed before any pilot. The pending pilot schema can support assignment and consent tracking. The shipped app collects ordinary study events and does not enroll users in experiments. Answer keys can be revealed only after a scored attempt, where the activity permits feedback.
