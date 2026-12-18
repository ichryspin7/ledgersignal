# Architecture and engineering decisions

## Relational model

```mermaid
erDiagram
    MEMBER ||--o{ ACCOUNT : owns
    MEMBER ||--o{ OUTREACH : receives
    CAMPAIGN_RUN ||--o{ OUTREACH : creates
    MEMBER {
        int id PK
        string email
        boolean marketing_allowed
        boolean email_allowed
        boolean sms_allowed
        boolean call_allowed
    }
    ACCOUNT {
        int id PK
        int member_id FK
        string kind
        int balance_cents
        date opened_on
        date last_activity_on
    }
    CAMPAIGN_RUN {
        int id PK
        string campaign
        string occurrence
        date as_of
        datetime started_at
        datetime finished_at
        int duplicates
    }
    OUTREACH {
        int id PK
        int run_id FK
        int member_id FK
        string campaign
        string occurrence
        string status
        string channel
        text reason
        text message
    }
```

The persisted member preferences are distinct from account attributes. Account balances are integers in cents, avoiding floating-point money representations. Deposit and loan account records share a compact synthetic account model. Foreign keys, nonnegative checks and a constrained outreach state protect basic invariants. SQLite foreign-key enforcement is enabled explicitly. SQLAlchemy translates the same model for PostgreSQL.

## Control flow

1. Pydantic validates API input. A campaign key is resolved against the defined registry.
2. The eligibility function evaluates active, temporally plausible account records and produces one candidate per member, including matched IDs and human-readable reasons.
3. The outreach planner evaluates promotional consent separately from communication consent, chooses a channel, and constructs a message (or a suppression reason).
4. The application creates a campaign audit run and checks for an existing outreach key. A unique database constraint and nested savepoint prevent duplicate records in races. The simulator executes only after reservation.
5. The result is persisted as pending, completed, suppressed, or failed. Completed email/SMS rows are simulations, not delivery receipts. Pending calls can transition to completed via a conditional UPDATE.
6. Execution-time run counters are saved separately from live outreach status aggregates. Later manual completion does not rewrite historical run counts.

Each execution commits once. Unexpected database errors roll back the session when it closes. Simulated-provider errors are recorded on the outreach row without aborting the whole run. Structured campaign JSON is emitted via logging; messages and contact details are not logged.

A production delivery integration would require an independently committed transactional outbox, reliable worker, provider-side idempotency or reconciliation, and explicit retry/approval policies. A synchronous network call inside the current transaction could otherwise send before a database failure. The current provider never contacts a network.

## Verification strategy

- Pure domain-rule boundary checks.
- Database-backed engine tests for suppression, duplicate protection, simultaneous executions, failures, and persistence across connection recreation.
- FastAPI TestClient integration tests, including HTTP validation and the call-state transition.
- Streamlit AppTest interaction tests against the real API through a TestClient-backed requests adapter.
- PostgreSQL 17 smoke test via seeded schema and occurrence retry.
- Actual HTTP smoke test and headless-browser screenshots, independently of the test-client fixture.

## Reproduction and extensibility

`ledgersignal/seed.py` uses fixed RNG/Faker seeds and an explicit as-of date for repeatable datasets. Fictional addresses use the reserved invalid email domain and demo phone range. The seed does not reset existing data.

`rules.json` changes numerical thresholds without modifying engine code. New campaign logic belongs in `campaigns.py`; channel formatting and delivery belong in `outreach.py`; API schema and routes belong in `schemas.py` and `api.py`. The dashboard consumes only the REST interface, not the ORM.

The development database is intentionally not checked into Git. The Compose configuration uses a named PostgreSQL volume; `.env.example` documents runtime settings rather than storing secrets. The API and dashboard bind to loopback by default outside containers.
