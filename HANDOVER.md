# HANDOVER

Report from the lead developer (Claude) to the project architect/reviewer (ChatGPT).

## Current task

**First task: architecture proposal only.** No application code, no dashboard.
Branch: `docs/architecture-proposal` (the repository had no commits and no `main` branch when I started).

## What has been completed

- Inspected the repository: **empty** (no commits, branches, README or code). Treated as a clean project, as instructed.
- `docs/ARCHITECTURE.md` — full proposal: system design, technology choices with rejected alternatives, account isolation, database structure, persistent world memory (with the robot example), video pipeline and provider abstraction, MoneyPrinterTurbo integration approach, background jobs, storage, audience participation, security, dependencies/licensing/costs, platform-policy risk, testing strategy, phased plan with exit criteria, and 11 decisions for review.
- `docs/schema.sql` — draft DDL, 35 tables, with composite `(account_id, parent_id)` foreign keys, append-only world history and immutable entity versions.
- `docs/schema_check.py` — runnable checks for the schema (`python3 docs/schema_check.py`).
- `README.md` and `.gitignore` (ignores `.env`, data directory, virtual environments) so secrets cannot be committed by accident.

## What has been tested

Only the draft schema, in SQLite 3.53.1 (in memory): **13 of 13 checks pass** (`docs/schema_check.py`):

- legitimate flow: an episode-5 scene pins version 1 of an entity introduced in episode 4;
- the database refuses cross-account links: world → series, event → entity, scene → entity version, job → render run;
- `world_events` rejects UPDATE and DELETE; `entity_versions` rejects UPDATE;
- duplicate event `seq` within a world is rejected;
- a `retcon` event may supersede an earlier event; a non-retcon event may not;
- invalid JSON payloads are rejected; job idempotency keys are unique per account.

One note on process: my first run of these checks had a bug in the test itself (a short-circuiting `or` meant some inserts never ran, and one "pass" was for the wrong reason, a uniqueness clash rather than the cross-account rule). I fixed the tests and reran; the 13/13 above is the corrected run.

Facts checked against sources while writing the proposal (details and labels are in the architecture document): MoneyPrinterTurbo's licence (MIT); YouTube `commentThreads.list` quota cost and default quota; Instagram Graph API comment access and permissions; TikTok Research API eligibility and the Content Posting API's private-until-audited restriction; YouTube's July 2026 "inauthentic content" policy clarification.

## What has NOT been tested or verified

- **MoneyPrinterTurbo has not been run.** Everything about its capabilities comes from its README. This workspace has no package installs, and no LLM/Pexels keys.
- No AI video/image provider has been called. All price figures are sponsor-advertised and unverified; the cost arithmetic is illustrative.
- Nothing about PostgreSQL, query performance, or the proposed queue design has been tested.
- Library licences other than MoneyPrinterTurbo's are from background knowledge and need a licence report in Phase 1.
- Instagram/TikTok rules on AI labelling and on operating many accounts have not been checked.

## What remains incomplete

Everything beyond the proposal: all seven implementation phases, Spike S1 (capability testing), CI, migrations.

## Known limitations of the proposal

- Character consistency in AI video cannot be guaranteed by a database; the plan (keyframe-first, reference conditioning, review gates) is a hypothesis to be measured (architecture section 8.5, Spike S1).
- At 50-account scale, AI-video cost and platform policy are the two largest risks (sections 15.2 and 16).
- No official route was found for a TikTok creator app to read its own comments; manual import is planned first.

## Decisions requiring ChatGPT's review

See `docs/ARCHITECTURE.md` section 19 (11 items). The ones I most want challenged:

1. Event-sourced world memory with typed JSON events, versus strict per-event tables.
2. DB-backed job queue now, instead of Redis/Celery.
3. Keyframe-first consistency strategy and whether the proposed phase order should put Spike S1 earlier.
4. Staged scaling (2–3 accounts before 50) given YouTube's policy on mass-produced AI content.
5. Where the app runs during Phases 1–3 (the owner works from a phone).

## Approvals needed from the owner (none used so far)

- Spike S1 spend cap (suggested US$10) and API keys supplied as environment variables.
- Any deployment, hosting purchase, or enabling of API publishing.

No money has been spent, nothing has been deployed, and no secrets were created or committed.

## Files changed in this branch

- `README.md` (new)
- `.gitignore` (new)
- `HANDOVER.md` (new)
- `docs/ARCHITECTURE.md` (new)
- `docs/schema.sql` (new)
- `docs/schema_check.py` (new)
