# Media Empire HQ

Platform for running many independent social-media accounts that produce short vertical videos from
long-running story series with persistent, consistent worlds.

**Status: architecture proposal under review. No application code yet.**

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — proposed architecture and implementation plan
- [`docs/schema.sql`](docs/schema.sql) — draft database schema
- [`docs/schema_check.py`](docs/schema_check.py) — runnable checks for the schema (`python3 docs/schema_check.py`)
- [`HANDOVER.md`](HANDOVER.md) — current handover report

Secrets are never committed: configuration comes from environment variables and `.env` is git-ignored.
