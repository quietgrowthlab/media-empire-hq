# Media Empire HQ — Proposed Architecture

**Status: PROPOSAL for independent review. Nothing in this document is implemented.**
The only executable artefact in this branch is `docs/schema_check.py`, which tests the draft database
schema (`docs/schema.sql`) in SQLite. Everything else is design.

Evidence labels used below: **[verified]** = checked against a source during this proposal,
**[unverified]** = a claim from a vendor README/marketing or from my own background knowledge,
**[untested]** = nothing has been run against it.

---

## 1. Purpose and scope

Media Empire HQ is a platform for operating 50+ independent social-media accounts, each producing
short vertical videos (9:16 MP4) from long-running story series whose worlds stay consistent from
episode to episode, with audience suggestions feeding future episodes.

Not in scope until approved: deployment, paid services, posting to real platforms.

## 2. Design principles

1. **Account-first.** No code path assumes a single account. Every row, file, job and cost belongs to one account.
2. **History is append-only.** World changes are events. Nothing silently overwrites canon.
3. **Replaceable engines.** Every external capability (LLM, image, video, voice, music, MoneyPrinterTurbo) sits behind an interface.
4. **Durable by default.** Work lives in the database and storage, never in a browser session or process memory.
5. **No spend without a gate.** Every paid call is estimated, ledgered and checked against a budget; large ones need a human approval.
6. **Honest capabilities.** UI only exposes what works. Provider capabilities are measured (Spike S1), not assumed.
7. **Small now, portable later.** SQLite + local disk + one worker now; PostgreSQL + object storage + many workers later, behind the same interfaces.

## 3. System overview

```mermaid
flowchart LR
  P["Phone / browser"] --> W["FastAPI app: dashboard + JSON API"]
  W --> S["Services (use-cases)"]
  S --> R["Repositories (all SQL, account-scoped)"]
  R --> DB[("SQLite now, PostgreSQL later")]
  S --> Q[("jobs table = durable queue")]
  WK["Worker process(es)"] --> Q
  WK --> PR["Provider layer"]
  PR --> L["LLM"]
  PR --> I["Image gen"]
  PR --> V["Video-clip gen"]
  PR --> T["TTS"]
  PR --> M["Music / SFX"]
  PR --> E["Video engines: MoneyPrinterTurbo adapter, native ffmpeg"]
  WK --> ST[("Storage: local disk now, S3-compatible later")]
  WK --> PL["Platform adapters: comments in, posts out"]
```

Two processes from day one: **web** (serves the dashboard/API, never renders) and **worker** (runs jobs).
Closing the browser, or restarting the web process, cannot lose or stop a render.

## 4. Technology choices

| Concern | Choice | Why | Rejected for now |
|---|---|---|---|
| Language/API | Python 3.11+, FastAPI, Pydantic v2 | Approved stack; same language as MoneyPrinterTurbo and most AI SDKs | — |
| Database | SQLite (WAL) local → PostgreSQL | Zero infrastructure now; SQL kept portable | Postgres from day one (extra setup before it is needed) |
| ORM/migrations | SQLAlchemy 2.x + Alembic | DB layer stays separate from business logic; migrations reviewable | Raw SQL everywhere |
| Dashboard | Server-rendered Jinja2 + HTMX + small CSS | Works well on a phone, no JS build step, fewer moving parts | React/Next SPA (can be added later; the JSON API will exist anyway) |
| Job queue | Database-backed queue behind a `JobQueue` interface | Durable, no Redis/broker to run, easy to inspect | Celery/RQ + Redis (extra infrastructure before needed) |
| Auth | Argon2id passwords, signed HttpOnly session cookies, CSRF tokens, per-account roles | Simple, standard, no third party | OAuth/SSO (later, if other humans join) |
| Config/secrets | Environment variables via pydantic-settings; `.env` git-ignored, `.env.example` committed | Required by the brief | Secrets in DB or code |
| Media assembly | ffmpeg (subprocess) | Standard, scriptable | — |
| Tests | pytest; fake providers; live-provider tests opt-in | CI never spends money | — |

## 5. Code layout (proposed)

```
app/
  api/            thin FastAPI routers (no business logic)
  web/            Jinja2 templates + HTMX partials
  domain/         pure logic, no DB/HTTP: world folding, continuity packs, scene planning
  services/       use-cases that orchestrate domain + repositories + queue
  repositories/   the ONLY place SQL lives; every method requires an AccountScope
  providers/      llm/ image/ video/ tts/ music/ footage/ engines/ (moneyprinterturbo, native)
  jobs/           queue, worker loop, handlers (job type -> service call)
  storage/        StorageBackend interface + LocalStorage
  platforms/      youtube/ instagram/ tiktok/ adapters + manual import
  core/           config, security, ids (ULID), logging
migrations/       Alembic
tests/
docs/
```

Dependency direction is one-way: `api/web -> services -> (domain, repositories, providers, jobs, storage)`.
`domain` imports nothing from the rest, so the world-memory rules are unit-testable without a database.

## 6. Account isolation

**Definitions.** *User* = a human who logs in. *Account* = one independent brand/identity (the 50+ unit).
*Channel* = an account's presence on one platform. A user can be a member of many accounts (`account_members`, roles owner/editor/viewer).

Isolation is enforced at five independent layers, so one mistake does not leak data:

1. **Request scope.** After login, each request resolves an `AccountScope(account_id, user_id, role)` after checking membership. No scope, no data access.
2. **Repository layer.** Every repository method takes an `AccountScope` and adds `account_id = :scope.account_id` itself. There is no repository method that fetches by bare id.
3. **Database constraints.** Every account-owned table has `account_id` and references its parents by **composite foreign key** `(account_id, parent_id)`. The database rejects a row in account A pointing at a parent in account B. **[tested]** — `docs/schema_check.py` proves this for worlds, events, scene refs and jobs.
4. **Storage paths.** All files live under `accounts/<account_id>/...`. Files are served only through an authenticated endpoint that checks the scope; the data directory is never mounted as static files.
5. **Credentials.** Platform tokens are encrypted at rest with a key from the environment (key id stored per row to allow rotation). Provider API keys (LLM, video, TTS) are environment variables, shared by the app but never stored in the DB.

Planned later: PostgreSQL row-level security as a sixth layer; a CI test that, for every repository method, runs as account B against account A's data and asserts empty/NotFound.

Per-account configuration (strategy, series, schedules, budgets, voices, style bible) is data, not code, so adding the 51st account is a form submission, not a deployment.

## 7. Database structure

Full DDL: [`docs/schema.sql`](schema.sql) (35 tables). Conventions: ULID text ids, UTC ISO-8601 timestamps, JSON in guarded TEXT columns.

| Group | Tables | Notes |
|---|---|---|
| Identity & access | `users`, `accounts`, `account_members`, `channels`, `credentials` | `channels.posting_mode` defaults to `manual_export` |
| Strategy & series | `strategies` (versioned), `series`, `posting_schedules`, `topics` | strategy and schedule are per account |
| Assets | `assets` | metadata + provenance (provider, model, prompt, seed, params); bytes live in storage |
| World memory | `worlds`, `world_entities`, `world_events`, `entity_versions`, `entity_assets`, `world_maps`, `continuity_rules`, `world_snapshots`, `event_proposals` | see section 8 |
| Episodes | `episodes`, `scenes`, `scene_entity_refs`, `episode_assets`, `render_runs` | scenes pin entity **versions** |
| Jobs | `jobs`, `job_dependencies`, `job_logs` | durable queue, section 10 |
| Cost & approvals | `usage_ledger`, `budgets`, `approvals` | spend gates |
| Audience | `suggestion_imports`, `audience_suggestions` | raw handles not stored by default (salted hash) |
| Publishing & analytics | `posts`, `metrics_snapshots` | `posts.ai_disclosure` defaults on |
| Audit | `audit_log` | who did what |

What the schema check proves **[tested, SQLite 3.53]**: 13/13 checks — cross-account links are refused by the database, `world_events` and `entity_versions` reject UPDATE/DELETE, event sequence numbers cannot repeat within a world, only `retcon` events may supersede another event, invalid JSON is refused, job idempotency keys are unique per account.
What it does **not** prove: query performance, PostgreSQL behaviour, or that this is the right set of columns — that is what the review is for.

## 8. Persistent world memory

### 8.1 Model

World memory is **event-sourced**:

- `world_entities` holds only permanent **identity** (id, kind, slug, canonical name). A row is never edited.
- `world_events` is the append-only history: `entity_introduced`, `entity_appearance_changed`, `entity_moved`, `entity_state_changed`, `entity_destroyed`, `location_changed`, `map_changed`, `fact_established`, `rule_added`, `retcon`. Each has a gapless per-world `seq`, the episode that caused it, and a validated JSON payload.
- `entity_versions` holds immutable appearance versions (description, prompt fragment, attributes). A new look is a new version.
- `entity_assets` links reference images (front/side/back, turnaround, expression sheet) to an entity and optionally a specific version.
- `world_maps` stores layout JSON (coordinates, adjacency) plus an optional rendered image.
- `continuity_rules` stores hard/soft rules ("antenna is always on the left").
- **Current state** is a fold of events up to a sequence number. `world_snapshots` is a rebuildable cache, never the source of truth.

Entities can be characters, creatures, buildings, vehicles, props, locations or factions, so the same machinery covers a robot, a base and a map.

### 8.2 Worked example — the robot

| Episode | What happens | Stored |
|---|---|---|
| 4 | Robot introduced | `entity_introduced` (seq 12), `entity_versions` v1 (red tin robot, one antenna), reference images approved and marked canonical |
| 5 | Robot appears again | Scene planner reads state at current seq, builds a **continuity pack** from v1 + reference images + rules; `scene_entity_refs` pins v1 to every scene it appears in |
| 6 | Robot loses an arm | Episode proposes the change; once approved: `entity_appearance_changed` (seq 31) + `entity_versions` v2. Episodes 4–5 remain pinned to v1 and are unchanged |
| 7 | Robot appears | Uses v2 and its new reference images |
| later | Episode 4's description turns out to have been wrong | A `retcon` event references seq 12 with a reason. Original stays visible forever; state folding ignores the superseded event from then on; already-rendered episodes keep their pinned versions |

### 8.3 The proposal gate

AI planning can propose world changes, but proposals land in `event_proposals` as `pending`. Only an approved proposal (human, or an auto-approve policy the owner has explicitly enabled per account) becomes a `world_event`. This is what stops generated output from silently rewriting canon. Audience suggestions enter through the same gate (section 12).

### 8.4 Continuity pack

For each scene the planner assembles: the pinned version's prompt fragment and canonical reference images for every entity present; current location and relevant state; the world's style bible; all applicable `must` rules. The pack is stored with the scene so any render can be reproduced and audited.

### 8.5 The hard part, stated plainly

A database can guarantee that we **ask for** the same robot every time. It cannot guarantee the video model **draws** it. Identity drift is a known weakness of text-to-video models **[unverified for the specific providers]**. The plan to reduce it:

1. **Keyframe-first**: generate still images of each scene with reference-image conditioning, then animate with image-to-video, rather than prompting video from text alone.
2. Short clips, pinned seeds where the provider supports them, consistent style bible.
3. A review gate on keyframes (default on) so drift is caught before paying for animation.
4. Optional automated similarity check against the canonical reference (vision model), used to flag, not to approve.

Whether this reaches acceptable quality is an empirical question answered in Spike S1 (section 9.4), with measured drift rates, before Phase 4 is built.

## 9. AI video factory

### 9.1 Pipeline

Each stage is an idempotent job. Outputs are assets with provenance; each stage has an optional human gate.

| # | Stage | Input → output | Provider interface | Gate |
|---|---|---|---|---|
| 1 | Topic generation | strategy + world state + approved audience events → `topics` | `LLMProvider` | approve topic |
| 2 | Script writing | topic + continuity → script | `LLMProvider` | optional |
| 3 | Scene planning | script → scenes, shot plan, entity refs, **event proposals** | `LLMProvider` | approve world changes |
| 4 | Keyframes | continuity pack → images | `ImageProvider` | review keyframes (default on) |
| 5 | Clips | keyframes/prompts → 3–15 s clips | `VideoClipProvider` | spend approval above threshold |
| 6 | Voice | narration → audio + word timings | `TTSProvider` | — |
| 7 | Subtitles | timings or transcription → captions | `SubtitleProvider` | — |
| 8 | Music/SFX | mood/timing → audio | `MusicProvider` | licence check |
| 9 | Render | all assets → 1080×1920 H.264/AAC MP4 | `VideoEngine` | — |
| 10 | QA | ffprobe checks (resolution, duration, codecs, audio present) + preview | native | final approval before any publish |

### 9.2 Provider abstraction

```python
class ProviderCapabilities:   # declared by each provider, verified by Spike S1
    text_to_video: bool; image_to_video: bool; reference_images: bool
    max_clip_seconds: int; aspect_ratios: list[str]; native_audio: bool

class VideoClipProvider(Protocol):
    name: str
    capabilities: ProviderCapabilities
    def estimate_cost(self, req: ClipRequest) -> Money: ...
    def submit(self, req: ClipRequest) -> ProviderTask: ...      # providers are usually async
    def poll(self, task: ProviderTask) -> ProviderResult: ...

class VideoEngine(Protocol):    # coarse: plan in, finished MP4 out
    name: str
    def render(self, plan: EpisodePlan, ctx: RenderContext) -> RenderResult: ...
```

Similar protocols exist for LLM, image, TTS, music, stock footage and subtitles. Providers are chosen per account/series by config, so an account can switch provider without code changes. A **fake provider** for every interface (deterministic placeholder output, zero cost) is built first and used by all automated tests.

### 9.3 MoneyPrinterTurbo as the initial, replaceable engine

What I read in its README **[unverified, nothing run]**: MIT licence **[verified]**; takes a topic or script and produces a video via an LLM script, stock footage (Pexels/Pixabay/Coverr), TTS, subtitles and music; offers a WebUI, a REST API (port 8080) and a CLI with batch files (up to 100 tasks); lists integrations with several AI-video services (Seedance, MiniMax H3, Veo/Kling via a gateway, others); can take local images/videos as materials; can publish to TikTok/Instagram/YouTube Shorts.

What it does **not** appear to have: any notion of persistent characters, world state or per-account isolation. Its stock-footage default does not meet the "original AI-generated footage" requirement; its AI-video integrations are the part worth testing.

Integration approach:

- Run it as a **separate sidecar process with its own virtual environment** (heavy dependencies, fast-moving project), called over its REST API or CLI. We never vendor or import it.
- Pin a specific release/commit; wrap it in a `MoneyPrinterTurboEngine(VideoEngine)` adapter.
- Two usage modes to evaluate: (a) *assembler* — we supply our own keyframes/clips/script/voice, it handles subtitles, music and render; (b) *end-to-end* — it generates everything from a script. Mode (a) fits the persistent-world requirement; mode (b) is a fallback for non-story content.
- A **native engine** (our own ffmpeg-based assembler) is the planned replacement if MoneyPrinterTurbo does not fit.
- Its bundled background music is documented as possibly copyright-problematic **[verified in README]**: we will not use it for anything published.

### 9.4 Spike S1 — measure before building (requires approval)

Before Phase 4, a time-boxed, budget-capped spike answers with data what each candidate can actually do. Output: `docs/capability-report.md` with raw numbers.

1. MoneyPrinterTurbo end-to-end baseline (stock footage path): does it run, how long, what quality.
2. MoneyPrinterTurbo with local materials (our images/clips as input).
3. For each shortlisted AI video/image provider: text→video, image→video, reference-image conditioning, native 9:16, max clip length, latency, failure rate, price per second, **commercial-use terms**.
4. Identity-drift test: one character, 10 different scenes, scored by a human and by a similarity check; repeat after a simulated appearance change (v1→v2).

Needs from the owner: approval of a spend cap (I suggest **US$10 total**) and the relevant API keys, supplied as environment variables, never pasted into the repo.

## 10. Background jobs

A durable queue in the `jobs` table, behind a `JobQueue` interface (so PostgreSQL `FOR UPDATE SKIP LOCKED`, Celery or a cloud queue can replace it later).

- **Separate worker process** (`python -m app.worker`); the web app only enqueues and reads status.
- **Claiming**: a single atomic `UPDATE ... WHERE id = (SELECT ... LIMIT 1) RETURNING *` that sets `locked_by`, `lease_expires_at`, `attempts+1`.
- **Leases and recovery**: workers heartbeat to extend the lease; a reaper re-queues jobs whose lease expired (crashed worker). Server restart loses nothing.
- **Dependencies (DAG)**: a job with unfinished dependencies is `blocked`; completing a job unblocks dependents in the same transaction. An episode render is a DAG of the stages in 9.1.
- **Retries**: exponential backoff with jitter; errors classified retryable vs permanent; after `max_attempts` the job is `failed` and appears in the dashboard with a retry button.
- **Idempotency**: stage outputs are keyed by hash of (stage, inputs). A handler checks for an existing asset before calling a provider, and async provider task ids are saved in the job, so a crash after submitting does not pay twice.
- **Limits and fairness**: per-queue worker slots, per-provider rate limits, and round-robin across accounts so one account's 100-topic batch cannot starve the others.
- **Spend gate**: before any paid call the handler writes an estimate to `usage_ledger`, checks `budgets`, and moves the job to `awaiting_approval` if over the threshold.
- **Safety**: ffmpeg runs with timeouts in a per-job temp directory; outputs are validated with ffprobe before being registered as assets.
- **Scale path**: SQLite allows one writer at a time, which is fine for one worker host. Moving to PostgreSQL is the trigger for multiple worker hosts.

## 11. Storage

`StorageBackend` interface (`put`, `get`, `exists`, `delete`, `signed_url`) with `LocalStorage` first.

```
data/
  db/mehq.sqlite3
  accounts/<account_id>/
    series/<series_id>/world/entities/<entity_id>/v<n>/{ref_front,ref_side,...}.png
    series/<series_id>/episodes/<nn>/scenes/<idx>/{keyframe,clip}.*
    series/<series_id>/episodes/<nn>/{audio,subtitles}/...
    series/<series_id>/episodes/<nn>/exports/<run_id>/final.mp4
    imports/
  tmp/<job_id>/        scratch, cleaned automatically
```

- The DB stores **relative keys** only, so moving to S3-compatible storage (S3, R2, MinIO) is a backend swap plus a copy.
- SHA-256 on every asset (de-duplication, integrity); provenance JSON on every generated asset.
- Path-traversal protection on all key handling; authenticated downloads only.
- Retention policy (delete scratch after N days; keep canonical references and final exports) decided in Phase 4.
- Rough size **[assumed]**: ~20 MB per 30 s 1080×1920 export; 1,500 videos/month ≈ 30 GB/month before intermediates.

## 12. Audience participation

Pipeline: **ingest → de-duplicate → filter spam/PII → score and cluster (LLM-assisted) → human review queue → convert to `event_proposal` → approval → `world_event`**. Suggestions never change the world directly.

What the platforms allow, as far as I could verify:

| Platform | Reading comments | Notes |
|---|---|---|
| YouTube | Data API `commentThreads.list` costs 1 quota unit per call; default 10,000 units/day per project **[verified]** | Uploads have their own, much smaller daily allowance on the same page **[verified, read once; re-check before relying]** |
| Instagram | Graph API `GET /<media-id>/comments` plus `comments` webhooks, for professional accounts; needs `instagram_manage_comments` (or the `instagram_business_*` equivalent) **[verified]** | Standard Access is enough for accounts you own/manage; Advanced Access (app review) if serving accounts you don't **[verified]** |
| TikTok | The official Research API excludes commercial/creator use per its FAQ **[verified]**; I found **no official route for a creator app to read its own comments** | Manual import is the primary TikTok path |

So: **manual import (CSV or paste) ships first for all three**, official-API adapters follow per platform where access is granted, and none of it depends on scraping. Privacy: store a salted hash of the author, not the handle, by default; keep only text needed for the idea; support deleting on request.

## 13. Scheduling, publishing and analytics

- `channels.posting_mode` defaults to **`manual_export`**: the system produces the MP4, caption and hashtags, and a human posts. `api_draft` and `api_publish` are opt-in per channel.
- TikTok's Content Posting API restricts content from unaudited clients to private viewing until an audit is passed **[verified]**; YouTube and Instagram posting also need app registration/review. Assume API publishing is a late, approval-heavy step.
- Every post carries an `ai_disclosure` flag, default on (see section 16).
- Analytics (`metrics_snapshots`) come from the platforms' official APIs where available; otherwise manual entry/import.

## 14. Security and secrets

- All secrets via environment variables; `.env` is git-ignored; `.env.example` lists names only.
- Logs never include keys/tokens; provider request logging redacts auth headers.
- Credentials table is encrypted; a rotation path exists via `key_id`.
- No open signup: the first user is created by a CLI command; login is rate-limited; no default passwords.
- The app is not exposed to the public internet by default. Phone access is via a private network/VPN or a reverse proxy with HTTPS, decided at deployment (which needs approval).
- Spend: hard budget caps and approval thresholds (section 10). No deployment or paid activation happens without explicit approval.

## 15. Dependencies, licensing and costs

### 15.1 Dependencies

| Component | Licence | Status |
|---|---|---|
| MoneyPrinterTurbo | MIT | **[verified]** |
| FastAPI, Pydantic, SQLAlchemy, Alembic, Uvicorn | MIT / BSD-style | [unverified, background knowledge; to be checked with a licence report in Phase 1] |
| Jinja2, HTMX | BSD | [unverified; check in Phase 1] |
| argon2-cffi, cryptography | MIT / Apache-2.0 or BSD | [unverified; check in Phase 1] |
| ffmpeg | LGPL or GPL depending on the build (e.g. x264 is GPL) | [unverified]; fine for internal use, matters only if we distribute binaries |
| Edge TTS (used by MoneyPrinterTurbo for free voices) | Uses an unofficial Microsoft endpoint | **Risk [unverified]**: not an official API, may break or breach terms for commercial use; budget for a paid TTS provider |
| Stock footage APIs (Pexels, Pixabay, Coverr) | Own terms | check terms before commercial use |
| AI image/video providers | Per-provider terms, often differing on commercial use and on training/retention | checked per provider in Spike S1 |

### 15.2 Costs

- **Phases 1–3: US$0** beyond existing tooling (local run, SQLite, local disk).
- **LLM scripting**: cents per video **[assumed]**.
- **AI video** is the dominant cost. README sponsors advertise from US$0.03/s (Video Rebirth) and about CNY 0.09/s at 768p (Metaso MiniMax H3) **[unverified marketing figures]**. Illustrative arithmetic: a 30 s fully generated video at US$0.01–0.03/s is about **US$0.30–0.90**; 50 accounts × 1 video/day × 30 days = 1,500 videos ≈ **US$450–1,350/month** for video generation alone, before images, retries after rejected drift, and TTS. Stock-footage videos cost a small fraction of that.
- **Hosting later**: a small VPS roughly US$5–40/month, managed Postgres from about US$15/month, object storage pennies at the volumes above **[assumed]**.
- All figures are placeholders until Spike S1 replaces them with measured numbers. Budgets and approval thresholds in the schema exist so none of this is spent unnoticed.

## 16. Platform-policy risk (decision needed)

This is a business risk to flag, not a reason to stop.

- YouTube's policy renamed "repetitious content" to **"inauthentic content"** (July 2025) and clarified it again in July 2026: repetitive, template-based, mass-produced AI content is ineligible for monetisation **[verified]**. The same policy says AI used to visualise **a character and narrative you invented** is acceptable when the result reflects the creator's vision and adds value, and it disallows AI personas giving finance/legal/health advice **[verified]**.
- Persistent, original story worlds are on the right side of that line. **50 accounts running one identical template pipeline is on the wrong side.** Mitigations built in: per-account strategy and style, human approval gates, `ai_disclosure` flag on every post, no automated engagement (likes/follows/comments), official APIs only.
- I have **not** yet verified Instagram's or TikTok's rules on AI labelling or on operating many accounts; that check is a Phase 6 prerequisite.
- Recommendation: **stage the rollout** — prove 2–3 accounts through real platform review and monetisation before Phase 7 scales to 50.

## 17. Testing strategy

- **Domain**: pure unit tests for event folding, retcon handling, continuity-pack assembly (golden files).
- **Isolation**: repository tests that attempt cross-account access; schema checks (exist now).
- **Queue**: crash-recovery, lease expiry, retry/backoff, idempotency and fairness tests using fake providers.
- **Pipeline**: end-to-end with fake providers producing placeholder media and a **real ffmpeg render**, validated by ffprobe (1080×1920, H.264/AAC).
- **Live provider tests**: marked `live`, skipped unless an env flag and a budget are present; never run in CI.
- Handover reports state exactly which of these have been run.

## 18. Implementation plan

| Phase | Deliverables | Exit criteria (all demonstrated, not claimed) |
|---|---|---|
| **Review gate** | This document | ChatGPT review; owner decisions in section 19 |
| **S1 Capability spike** (parallel, needs approval + keys) | `docs/capability-report.md` | Measured capabilities, costs, drift rates for shortlisted providers |
| **1** Foundation | Repo skeleton, config, Alembic migrations for identity/accounts, auth with session + CSRF, `AccountScope`, base repository, minimal mobile dashboard shell, CI, `.env.example` | Login works; account switcher works; isolation tests pass; migrations apply on empty DB |
| **2** Accounts & series | Account/channel/strategy/series CRUD, schedules (data only), budgets | Create two accounts and prove they cannot see each other's data in UI and API |
| **3** World memory | Entities, versions, events, proposals, reference-image upload, maps, rules, state viewer ("world at episode N"), retcon flow | Robot scenario from 8.2 reproduced in tests and in UI; history viewer shows events; no UPDATE path to history |
| **4** Pipeline & jobs | `JobQueue`, worker, leases, retries, DAG, idempotency, ledger/approvals, provider interfaces, fake providers, first real providers chosen by S1, MoneyPrinterTurbo adapter | Kill the worker mid-render and it resumes; no double spend; fake-provider E2E renders a valid MP4 |
| **5** Episode studio | Topic → script → scenes → keyframe review → clips → voice → subtitles → music → render → QA → export | One full episode produced end-to-end with a pinned continuity pack; episode N+1 reuses episode N's entities |
| **6** Audience, scheduling, analytics | Manual import first, then official-API adapters where access is granted; review queue → proposals; scheduler; metrics import | Suggestion becomes an approved world event that shows up in a later episode |
| **7** Multi-account automation | Per-account autopilot with budgets/approvals, fairness tuning, monitoring, optional Postgres/cloud migration | Staged: 3 accounts first, then expand; **only after the section 16 check** |

Each phase: feature branch, small commits, `docs/ARCHITECTURE.md` and `HANDOVER.md` updated, report to ChatGPT before the next phase starts.

## 19. Decisions requested from the reviewer / owner

1. **Where does it run in Phases 1–3?** The owner works from a phone. Options: the owner's computer (free), GitHub Codespaces (free hours, no install on the owner's machine), or a small VPS (costs money, needs approval). The current Claude workspace has package installs disabled, so I cannot run the app here until that is changed.
2. **Branching**: the repo has no `main` yet. Confirm: create `main` from this proposal after review, then one feature branch per phase.
3. **World events**: typed events with validated JSON payloads (proposed, flexible) versus a strict table per event type (more rigid, heavier).
4. **Job queue**: accept the DB-backed queue now, with Redis-based replacement only when measurements justify it?
5. **Dashboard**: accept server-rendered HTMX rather than an SPA?
6. **Approval defaults**: world-event approval and spend approval ON by default; auto-approve only as an explicit per-account opt-in?
7. **Keyframe-first strategy** (8.5) for consistency, and the keyframe review gate being on by default.
8. **Spike S1**: approve a spend cap (suggested US$10) and supply API keys via environment variables.
9. **Staged scaling** (section 16): 2–3 accounts proven before expanding toward 50.
10. **Multi-user**: will other humans use accounts (roles are in the schema), or is it a single owner for now?
11. **Audience data retention/privacy** posture (hashed authors, deletion on request).

## 20. Known risks

- AI video identity drift may make strict continuity expensive or impossible with current models (8.5). Mitigation: S1 measurement and a human gate.
- AI video cost at 50-account scale (15.2).
- Platform policy and API access limits (12, 13, 16).
- MoneyPrinterTurbo churn and heavy dependencies; mitigated by sidecar isolation and the native-engine fallback.
- SQLite single-writer limits; mitigated by the interface boundaries and a planned PostgreSQL move.
- Free TTS depends on an unofficial endpoint (15.1).
- Scope: seven phases is a lot of surface; each phase is gated so a failed assumption surfaces early.
