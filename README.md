# fastapi-starter

Reference backend starter: **FastAPI, PostgreSQL, SQLAlchemy 2, Alembic, JWT auth, pytest**.
Demo domain: support tickets, the same domain as
[react-ts-starter](https://github.com/Best-Verie/react-ts-starter), so the two connect later.

## Requirements

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) (`pip install uv` works; the standalone installer is faster)
- PostgreSQL 16: either Docker (`compose.yaml`) or a local install

## Quick start

```bash
uv sync                                   # create .venv and install everything
cp .env.example .env                      # PowerShell: Copy-Item .env.example .env
# edit .env: set JWT_SECRET_KEY (see the command in the file) and DATABASE_URL

docker compose up -d db                   # or use your own PostgreSQL (see below)
uv run alembic upgrade head               # create the tables
SEED_USER_PASSWORD='choose-a-long-password' uv run python -m app.cli.seed
uv run uvicorn app.main:create_app --factory --reload
```

Open http://localhost:8000/docs, call `POST /api/v1/auth/login` with
`agent@example.com` and your seed password, then click **Authorize** and paste the
`accessToken`.

PowerShell sets the seed password like this:

```powershell
$env:SEED_USER_PASSWORD = 'choose-a-long-password'; uv run python -m app.cli.seed
```

### Using a local PostgreSQL instead of Docker

```sql
CREATE ROLE tickets LOGIN PASSWORD 'tickets';
CREATE DATABASE tickets OWNER tickets;
CREATE DATABASE tickets_test OWNER tickets;
```

If port 5432 is already used by a local PostgreSQL and you still want Docker, set
`POSTGRES_PORT=5433` in `.env` and use port 5433 in both database URLs.

## Configuration

All settings live in `app/core/config.py` and come from the environment or `.env`.

| Variable                   | Required | Default                      | Notes                                             |
| -------------------------- | -------- | ---------------------------- | ------------------------------------------------- |
| `JWT_SECRET_KEY`           | **yes**  | none                         | At least 32 chars. The app won't start without it |
| `DATABASE_URL`             | no       | `...@localhost:5432/tickets` | SQLAlchemy URL, `postgresql+psycopg://...`        |
| `TEST_DATABASE_URL`        | no       | `.../tickets_test`           | pytest only. Name must end in `_test`             |
| `ENVIRONMENT`              | no       | `local`                      | `production` hides `/docs`                        |
| `CORS_ORIGINS`             | no       | `["http://localhost:5173"]`  | JSON list                                         |
| `ACCESS_TOKEN_TTL_MINUTES` | no       | `15`                         |                                                   |
| `REFRESH_TOKEN_TTL_DAYS`   | no       | `14`                         |                                                   |
| `REFRESH_COOKIE_SECURE`    | no       | `true`                       | `false` only for plain-HTTP local dev             |
| `LOGIN_MAX_FAILURES`       | no       | `5`                          | Per email + IP, per `LOGIN_LOCKOUT_MINUTES`       |
| `LOG_LEVEL`                | no       | `INFO`                       |                                                   |

## Commands

| Command                                                 | What it does                     |
| ------------------------------------------------------- | -------------------------------- |
| `uv run uvicorn app.main:create_app --factory --reload` | Dev server on :8000              |
| `uv run pytest`                                         | Tests (needs PostgreSQL)         |
| `uv run ruff format .`                                  | Format                           |
| `uv run ruff check .`                                   | Lint (incl. security rules)      |
| `uv run mypy`                                           | Strict type check                |
| `uv run alembic upgrade head`                           | Apply migrations                 |
| `uv run alembic revision --autogenerate -m "message"`   | New migration from model changes |
| `uv run alembic downgrade -1`                           | Roll back one migration          |
| `uv run python -m app.cli.seed`                         | Demo users and tickets           |
| `docker compose up --build`                             | PostgreSQL + API in containers   |

## Architecture

```
app/
  main.py            create_app(): middleware, error handlers, routers
  core/              config, errors, logging, request-ID middleware, security, rate limit
  db/                declarative base, engine and session lifecycle
  models/            SQLAlchemy tables (User, Ticket, RefreshToken)
  schemas/           Pydantic request/response models (camelCase JSON)
  repositories/      queries only: no business rules, no commits
  services/          business rules, permissions, transactions (commit here)
  api/
    health.py        /health (liveness), /health/ready (database check)
    deps.py          get_db, get_current_user, require_roles, rate limiter
    v1/routes/       auth, tickets, users: thin, they call services
  cli/seed.py        demo data
migrations/          Alembic
tests/               API, migration and unit tests
```

**Request flow:** route → dependencies (`get_db`, `get_current_user`) → service (rules and
permissions) → repository (SQL) → model. Services raise `AppError` subclasses. The handlers in
`core/errors.py` turn every error into the same JSON shape:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Request validation failed.",
    "fieldErrors": { "title": "String should have at least 5 characters" },
    "requestId": "9f1c..."
  }
}
```

`fieldErrors` maps straight onto form fields in the React starter.

## API

| Method | Path                       | Who            | Notes                                                   |
| ------ | -------------------------- | -------------- | ------------------------------------------------------- |
| POST   | `/api/v1/auth/register`    | anyone         | Creates a `member`                                      |
| POST   | `/api/v1/auth/login`       | anyone         | Access token in body, refresh token in cookie           |
| POST   | `/api/v1/auth/refresh`     | refresh cookie | Rotates the refresh token                               |
| POST   | `/api/v1/auth/logout`      | anyone         | Revokes the token family                                |
| GET    | `/api/v1/auth/me`          | logged in      |                                                         |
| GET    | `/api/v1/tickets`          | logged in      | `q, status, priority, assigneeId, sort, page, pageSize` |
| POST   | `/api/v1/tickets`          | logged in      |                                                         |
| GET    | `/api/v1/tickets/{id}`     | owner or staff | 404 for other members' tickets                          |
| PATCH  | `/api/v1/tickets/{id}`     | owner or staff | Members: title/description/priority while open          |
| DELETE | `/api/v1/tickets/{id}`     | admin          |                                                         |
| GET    | `/api/v1/users/assignable` | agent, admin   | For the assignee picker                                 |
| GET    | `/health`, `/health/ready` | anyone         | Liveness and readiness                                  |

Roles: **member** (end user), **agent** (handles tickets), **admin** (everything, incl. delete).

## Auth in short

- Passwords: Argon2id via `pwdlib`. Unknown email and wrong password take the same time and
  return the same message.
- Access token: JWT, 15 minutes, sent as `Authorization: Bearer ...`. The client keeps it in
  memory, not in localStorage.
- Refresh token: random value, stored **hashed** in `refresh_tokens`, sent as an `HttpOnly`,
  `SameSite=Strict` cookie scoped to `/api/v1/auth`. Every refresh rotates it. Reusing an old
  one revokes the whole family (stolen-token detection).
- The user is loaded on every request, so disabling an account works immediately.
- Login is rate limited per email + IP.

## Testing

Tests run against real PostgreSQL. The schema is built by running the Alembic migrations, each
test runs inside a rolled-back transaction, and two tests check that migrations go down and up
cleanly and match the models (`alembic check`).

```bash
uv run pytest
uv run pytest tests/test_tickets.py -k pagination -v
```

## Security checklist

- [x] No secrets in the repo. `JWT_SECRET_KEY` is required and `.env` is git-ignored
- [x] Passwords hashed with Argon2id, refresh tokens hashed with SHA-256
- [x] Object-level access: members only see their own tickets (404, not 403)
- [x] Validation on every input. `pageSize` capped at 100. Search escapes `%` and `_`
- [x] 500 errors hide internals and log the details with a request ID
- [x] Login brute-force limit
- [x] Container runs as a non-root user
- [ ] Rate limiter is per process (move it to Redis for several workers)
- [ ] No HTTPS termination or security headers: put a reverse proxy in front
- [ ] No audit log of who changed what

## Troubleshooting

| Problem                                             | Fix                                                                    |
| --------------------------------------------------- | ---------------------------------------------------------------------- |
| `jwt_secret_key Field required` on start            | Set `JWT_SECRET_KEY` in `.env` (32+ chars)                             |
| `password authentication failed for user "tickets"` | Wrong `DATABASE_URL`, or the role doesn't exist (see local PostgreSQL) |
| `relation "..." does not exist`                     | Run `uv run alembic upgrade head`                                      |
| `Refusing to run tests against 'tickets'`           | `TEST_DATABASE_URL` must point at a database ending in `_test`         |
| Docker: `port is already allocated` on 5432         | Set `POSTGRES_PORT=5433` (see Quick start)                             |
| Browser never sends the refresh cookie on `http://` | Set `REFRESH_COOKIE_SECURE=false` for local dev                        |
| The `alembic check` test fails                      | A model changed without a migration: run `revision --autogenerate`     |

## Known limitations and next steps

- Sync SQLAlchemy (see ADR 0001). Fine for this load. Revisit for heavy I/O fan-out.
- No idempotency keys on `POST /tickets`, so a retried request can create a duplicate.
- No comments, attachments or audit trail on tickets yet (capstone scope).
- No metrics or tracing export. Logs are JSON with request IDs, ready for a log pipeline.
- Docker files are checked by CI (`docker build`) but haven't been run on a developer machine.

## Decisions

See [docs/adr](docs/adr).
