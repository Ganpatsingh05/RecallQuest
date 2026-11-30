# RecallQuest

RecallQuest is a Python study platform with adaptive games and a memory-aware daily review plan. It estimates which concepts are at risk, chooses a practice format, and shows how the estimate and earned mastery change over time. Its capstone research compares recall models and scheduling policies under reproducible conditions.

## What it solves

Reviewing every concept at the same interval can waste time on familiar material and miss concepts that are becoming harder to recall. RecallQuest ranks due material against a daily budget and explains why a concept and game were selected.

- Learn from 80 concepts across eight topics. Each concept has an introduction, two prompt variants and server-side answer keys.
- Play Memory Match, Recall Rush, Fill the Gap and eligible Sequence Master challenges. Complete an initial unaided baseline or a standardized delayed check.
- See estimated recall, next review dates, prerequisite topics, mastery, streaks, XP and delayed recall trends.
- Compare prediction and simulator results on the Progress screen. The live Python estimator uses a documented heuristic prior. The learned vocabulary model is evaluated separately.

## Quick start with Docker

Install Docker with Compose support, copy `.env.example` to `.env`, then start the stack.

```powershell
Copy-Item .env.example .env
docker compose up --build
```

On macOS or Linux, use `cp .env.example .env`. Open [the local dashboard](http://localhost:4173) and use **Maya · Demo** or **Dev · Demo** to compare two synthetic learning histories. Register a fresh account to try onboarding. Interactive API documentation is available at [Swagger UI](http://localhost:4173/api/docs). The Swagger UI assets require internet access. The application itself serves local assets.

Docker Compose uses PostgreSQL and applies the Alembic migration and catalog seed on startup. The demo is loopback-only with sample credentials. For a hosted installation, enable secure cookies behind TLS, turn off synthetic access, replace database credentials, and scope proxy trust to your infrastructure.

## Development without Docker

Use Python 3.10–3.12 and Node 22. The commands below run from the repository root in PowerShell. In POSIX shells, use `source .venv/bin/activate`, `export PYTHONPATH=backend:.`, `export DEMO_ENABLED=true` and `npm` in place of `npm.cmd`.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements-dev.txt -r research/requirements.txt
$env:PYTHONPATH = "backend;."
$env:DEMO_ENABLED = "true"
python -m alembic -c backend/alembic.ini upgrade head
python -m recallquest.seed
python -m uvicorn recallquest.main:app --port 8000
```

In a second terminal:

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

Open [the development dashboard](http://localhost:5173). Native development defaults to an ignored SQLite database. To use PostgreSQL, set `DATABASE_URL` to a SQLAlchemy `postgresql+psycopg://` URL for a database you manage before running the migration. Restart the API after changing its settings.

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | Full database URL for native development or a hosted environment |
| `DB_HOST`, `DB_PASSWORD` | Compose’s PostgreSQL connection settings |
| `POSTGRES_PASSWORD` | Compose database initialization password |
| `DEMO_ENABLED` | Seed and allow access to synthetic accounts when set to true |
| `SESSION_SECURE` | Require HTTPS for the session cookie when set to true |
| `RECALLQUEST_API` | Optional Vite proxy override, defaulting to `http://127.0.0.1:8000` |

## Architecture

| Area | Responsibility |
| --- | --- |
| `frontend/src` | React, TypeScript, Tailwind CSS and Recharts learner experience |
| `backend/recallquest` | FastAPI, Pydantic and SQLAlchemy API, content, scoring, authentication and policy |
| `backend/migrations` | Versioned PostgreSQL and SQLite schema via Alembic |
| `research` | NumPy, SciPy and scikit-learn training, evaluation and simulation |
| `backend/tests`, `frontend/e2e` | Policy, API, research and full-browser verification |
| `docs` | Architecture, data dictionary, model card, demo, poster and verification |

See [Architecture and API](docs/architecture.md) for the sequence diagram, routes, database schema and concurrency design.

## Testing

```powershell
$env:PYTHONPATH = "backend;."
python -m pytest -q backend/tests
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend test
```

For PostgreSQL integration, point `RECALLQUEST_TEST_DATABASE_URL` at a dedicated test database before running pytest. For browser tests, keep the local API and frontend running with synthetic accounts enabled, then run `npx playwright install chromium` and `npm.cmd run test:e2e` from `frontend`. Set `RECALLQUEST_BASE_URL` for an alternate preview port and `RECALLQUEST_BROWSER_CHANNEL` to use an installed Chromium-based browser. GitHub Actions defines both database test paths and runs the browser suite.

## Research

The benchmark evaluates a population curve, logistic regression, HLR and regularized personalized HLR on Duolingo vocabulary traces. Logistic regression had the lowest held-out NLL and plain HLR had the lowest event MAE. The personalized HLR NLL gain interval crossed zero. In the reference eight-minute simulation, uncertainty-aware scheduling outperformed the point-estimate adaptive policy but trailed SM-2. Read the full [research report and model card](docs/research.md) for assumptions, limitations, source and reproduction commands.

## Screenshots

See the [desktop dashboard](docs/screenshots/dashboard.png), [Memory lab](docs/screenshots/memory-lab.png) and [mobile dashboard](docs/screenshots/mobile.png). These show seeded synthetic profiles.

## Demo and project handoff

- [Seven-minute demo and contribution matrix](docs/demo.md)
- [Printable research poster](docs/poster.html)
- [Requirement checklist and verification record](docs/verification.md)

**Repository name** `recallquest`  
**Repository description** Adaptive Python practice with explainable memory models, learning games and reproducible offline evaluation.

Suggested commits are `feat(api): implement transactional study sessions and review policy`, `feat(web): build the adaptive practice workspace`, and `research: reproduce prediction and scheduler comparisons`.

The capstone team maintains application code and authored instructional content. The contribution matrix records proposed ownership for five members. Contributors can use a feature branch, run the checks above and submit a pull request with the affected workflow and test evidence. Third-party data has separate terms.

## Future work

Validate the recall model on Python-domain data with instructor-reviewed questions. Run the controlled game-routing pilot after supervisor approval and consent. Extend Sequence Master coverage, consider Bug Hunter and Knowledge Boss, and compare calibrated uncertainty or FSRS once compatible evidence is available.
