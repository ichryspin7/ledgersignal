# LedgerSignal

**Credit union outreach automation engine** · v0.1.0

LedgerSignal is an AI-assisted software engineering portfolio project that automates the manual work of finding accounts that need outreach, generating communications, and tracking employee follow-up.

I previously worked as a teller and consultant at Canvas Credit Union. Our team contacted members about unfunded accounts, savings qualification requirements, and promotional opportunities. LedgerSignal is my independently motivated prototype of how that workflow could be automated. It is not affiliated with Canvas, and the campaign rules are fictional rather than a reproduction of its policies.

![LedgerSignal running operations overview](docs/screenshots/overview.png)

## What it does

- Generates 1,000 reproducible fictional members and their linked deposit and loan accounts.
- Evaluates five configurable campaign types, returning member-level qualification reasons and matching account IDs.
- Generates personalized email, SMS, or employee call scripts; suppresses prohibited channels and promotional outreach for opted-out members.
- Records campaign runs and outreach states in a relational database, with a database-enforced idempotency key.
- Exposes a documented REST API and a Streamlit operations dashboard for previews, execution, delivery history, member inspection, and call completion.

No messages are transmitted, no real data is collected, and promotional filtering is **not** loan underwriting or approval.

## Quick start (macOS or Linux)

Python 3.12 or 3.13 is recommended. The direct dependencies are pinned to the versions used in development. ARM64 macOS Python 3.13 dependency resolution was checked; the actual Mac installation has not yet been run.

```bash
git clone https://github.com/ichryspin7/ledgersignal.git
cd ledgersignal
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
./scripts/dev.sh
```

The startup script initializes a local SQLite database when empty and starts both services. Open:

- Operations dashboard: http://127.0.0.1:8501
- Interactive API documentation: http://127.0.0.1:8000/docs

Use Ctrl+C to stop the services. Rerun the startup script to reuse the persistent database. No database server or API key is required.

For a fixed demonstration date, before initialization run:

```bash
python -m ledgersignal.seed --count 1000 --as-of 2026-12-18
```

Select December 18, 2026 in the dashboard's eligibility snapshot. Seeding does not replace existing records. For an entirely fresh demo, use a new database path via `DATABASE_URL=sqlite:///./another-demo.db` rather than deleting an existing database.

### PostgreSQL via Docker Compose

With Docker Desktop or Docker Engine and Compose installed:

```bash
docker compose up --build
```

This defines a PostgreSQL 17 database with a persistent volume, seed-and-API container, and dashboard container. Local demo credentials in the Compose file are **not production credentials**. PostgreSQL 17.12 was independently smoke-tested against the same SQLAlchemy schema and API; the Docker build itself has not been executed in the development environment.

For an existing PostgreSQL server, export a SQLAlchemy URL such as `postgresql+psycopg://user:password@localhost:5432/ledgersignal` as `DATABASE_URL`, initialize the dedicated demo database with the seed command, and run the services. Keep real credentials out of Git.

## Campaign engine

| Campaign | Illustrative criteria | Candidates in fixed-date demo |
|---|---|---:|
| Unfunded account | Active, never-funded deposit account 23–29 days old with zero balance | 97 |
| High-yield qualification | Funded high-yield account missing 12 debit transactions or direct deposit | 230 |
| Auto loan outreach | Fictional vehicle-interest flag and no active auto loan on file | 183 |
| HELOC outreach | Fictional self-reported homeownership and no active HELOC on file | 364 |
| Dormant account | Funded, active deposit account with at least 180 days of inactivity | 86 |

Counts are measured before communication suppression. Members can qualify for multiple campaigns. Rule thresholds live in [rules.json](ledgersignal/rules.json); selection and explanations are in [campaigns.py](ledgersignal/campaigns.py). These thresholds are configurable demo assumptions, not institution policies.

![Campaign preview and execution controls in the running dashboard](docs/screenshots/campaign-workspace.png)

### Idempotency and consent

A campaign occurrence is a human-readable execution identifier (by default, the selected date). The database uniquely constrains `(campaign, occurrence, member_id)`. A repeat execution records an audit run but skips members already processed for that occurrence—even if a different channel is requested. A member with multiple matching accounts gets one outreach record with all matching reasons.

The implementation reserves a unique record inside a savepoint before simulated delivery. Campaigns choose the first permitted channel (email, SMS, then call), or honor an explicitly selected channel; lack of permission results in a persisted suppression. Promotional consent is checked separately from channel consent.

Email and SMS delivery are purely simulated. Calls remain pending until the operator records a synthetic outcome, using an atomic state transition.

![Employee call queue with an editable completion control](docs/screenshots/call-queue.png)

## Architecture

```mermaid
flowchart LR
    A[Streamlit dashboard] -->|HTTP JSON| B[FastAPI]
    B --> C[Pydantic validation]
    B --> D[Campaign eligibility engine]
    D --> E[Outreach planning / consent]
    E --> F[Simulated delivery provider]
    B --> G[SQLAlchemy]
    D --> G
    E --> G
    G --> H[(SQLite or PostgreSQL)]
    I[Faker seed CLI] --> G
```

| Layer | Technology |
|---|---|
| API and validation | FastAPI, Pydantic |
| Domain logic | Python, configurable JSON rules |
| Persistence | SQLAlchemy ORM, PostgreSQL / SQLite |
| Operations interface | Streamlit |
| Data generation | Faker, seeded random generator |
| Quality / delivery | pytest, Docker Compose, GitHub Actions |

See [architecture.md](docs/architecture.md) for data relationships, transaction boundaries, design tradeoffs and extension points.

## REST API

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Database connectivity and simulation mode |
| GET | `/members`, `/members/{id}` | Member records and preferences |
| GET | `/accounts` | Linked accounts; optional member filter |
| GET | `/campaigns` | Campaign descriptions and counts |
| GET | `/campaigns/{key}/eligible` | Eligibility reasons and message preview |
| POST | `/campaigns/{key}/execute` | Persist and simulate an occurrence |
| GET | `/outreach` | Filtered outreach ledger |
| POST | `/outreach/{id}/complete-call` | Complete a pending simulated call |
| GET | `/runs` | Execution-time audit records |
| GET | `/statistics` | Aggregate member and campaign metrics |

For the fixed-date seeded demo:

```bash
curl -s "http://127.0.0.1:8000/campaigns/unfunded/eligible?as_of=2026-12-18&limit=3"

curl -s -X POST "http://127.0.0.1:8000/campaigns/unfunded/execute" \
  -H "Content-Type: application/json" \
  -d '{"as_of":"2026-12-18","occurrence":"demo-2026-12-18","channel":"auto"}'
```

Run the second command twice and inspect the `duplicates` count. The API returns HTTP 201 for newly recorded run audits, HTTP 404 for unknown resources, HTTP 422 for invalid inputs, and HTTP 409 for invalid call state transitions.

## Verification

```bash
python -m pytest -q
python -m pip check
```

Release development results (December 18, 2026):

- **22 tests passed** on Python 3.12, including eligibility boundaries, invalid input, opted-out members, channel fallback, provider failure, concurrent duplicate prevention, persistence after re-opening the DB, API responses, and dashboard controls.
- Real PostgreSQL 17.12 smoke test passed: 1,000 members, 2,288 accounts, 97 eligible unfunded-account members, and a rerun skipped all 97.
- Browser-smoke-tested dashboard overview, campaign preview, call queue, and ledger; screenshots are from the actual running application. The automated dashboard test exercised all six pages and both mutation controls.
- Three live simulated campaign runs generated 366 records: 248 completed, 70 pending, 48 suppressed, 0 failed. A fourth repeated occurrence generated zero new records and 97 duplicate skips. Provider failures were independently exercised in the unit suite.
- A Starlette TestClient deprecation warning about HTTPX was present; no test failures. GitHub Actions is configured for Python 3.12/3.13 and a real PostgreSQL service. Hosted CI is separate from the local test evidence.

## Limitations and roadmap

This is a learning and evaluation prototype, not production banking software.

- No authentication, role-based access, real credit decisions, regulatory-compliance claim, encryption-at-rest configuration, or production security review. Run on localhost with synthetic data only.
- Eligibility uses a synthetic current snapshot, not historical account reconstruction. The selected date changes date-based evaluation but is not a real historical time machine.
- No real-provider integration, durable external delivery outbox, retry policy, scheduling, operator approval, or multi-user permissions. The synchronous simulated provider contract is intentionally replaceable.
- Rules are file-based, not versioned per run; reasons and selected output are persisted, but rule snapshots are not. Schema migration tooling is deferred.
- Dashboard lists at most 1,000 matching records; API pagination supports further access.
- PostgreSQL integration verified directly; Docker Compose runtime and native macOS execution remain to be validated.

Future work: authenticated operations, versioned rules and migrations, job scheduling, provider sandbox adapters, transactional outbox, observability, and controlled AWS deployment.

I am actively studying and reverse-engineering the AI-assisted implementation to develop independent engineering competence. The motivation comes from my own credit union experience; the source was built with AI assistance and tested, rather than represented as independently authored production software.
