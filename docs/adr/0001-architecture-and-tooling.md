# 0001: Architecture and tooling

Date: 2026-12-01
Status: Accepted

## Context

A reusable backend reference for the support-tickets domain. It has to be easy to run and
explain, safe by default, and ready to connect to the React starter.

## Decisions

**uv** for environments and locking. One tool, fast, and `uv.lock` makes installs repeatable.

**Sync SQLAlchemy 2 with psycopg 3, not async.** FastAPI runs sync routes in a thread pool,
so a sync stack handles normal CRUD load fine and is simpler to write, test and debug. Async
pays off for many concurrent slow I/O calls, which this app doesn't have yet.

**Layers: routes → services → repositories.** Routes stay thin. Services hold business rules,
permissions and the transaction boundary (they call `commit()`). Repositories only build
queries. No generic base repository: each one has the methods it needs.

**Enums stored as VARCHAR + CHECK constraint**, not native PostgreSQL ENUM types. Adding a
status later is a simple migration, not `ALTER TYPE`.

**camelCase JSON, snake_case Python** via a shared `ApiSchema` base with an alias generator.
The frontend gets idiomatic JSON without hand-written aliases.

**One error shape** (`{"error": {code, message, fieldErrors, requestId}}`) for every failure,
including validation and unknown routes.

**JWT access token + rotating opaque refresh token in an HttpOnly cookie.** Short-lived
access tokens keep a stolen token's value low. Refresh tokens are stored hashed, so they can
be revoked, and reuse of a rotated token revokes the whole family.

**Tests on real PostgreSQL**, schema built from the migrations, each test rolled back.
SQLite would hide PostgreSQL-specific behaviour (constraints, `ILIKE`, row locks).

**Ruff (with bandit security rules) and mypy strict** in CI.

## Consequences

- PostgreSQL is required to run the tests (Docker compose or local install).
- Adding a feature means a model, a migration, schemas, a repository, a service and routes.
  That's more files, but each one has one job.
- The login rate limiter is in memory. It must move to Redis before running several workers.
