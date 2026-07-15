# Durable Storage Migration — Managed Postgres + S3 Blobs

**Date:** 2026-07-15
**Branch:** `worktree-feat+durable-storage`
**Status:** Approved design — ready for implementation plan

## Problem

The deployed backend keeps *all* state on the Lightsail instance's local disk:

- **Metadata** (streamers / sessions / clips / jobs) in a SQLite file `prism.db`
  inside the docker named volume `prism-data` (`/data/prism.db`).
- **Large blobs** (source videos + logs, rendered clips, ASR transcripts, fx-cache)
  as files under `/data/{sessions,renders,transcripts,fx-cache}`.

Both live only on that one instance's volume. Any event that replaces the
Lightsail instance destroys everything. The most common trigger is editing
`infra/app/user_data.sh`: because `user_data = file(...)`, *any* change forces
Terraform to replace `aws_lightsail_instance.prism`, and the new instance boots
with an empty disk. `terraform destroy`/`taint`, a bundle/AZ/blueprint change, or
instance failure have the same effect. There is no backup, snapshot, or off-box copy.

## Goal

Make the deployed backend **stateless** so redeploys and instance replacement never
lose data ("完整 durable"):

- Metadata → **Lightsail Managed Database (PostgreSQL)**, a resource whose lifecycle
  is decoupled from the instance.
- Durable blobs → **Amazon S3** (`prism-data` bucket), decoupled from the instance.
- One-time migration of the existing SQLite rows and on-disk files.

Developers must be able to connect their local machine to the **same production DB**
for testing, via an SSH tunnel through the existing instance (the instance acts as a
proxy/bastion).

## Decisions (all confirmed)

| Decision | Choice |
|---|---|
| Managed DB platform | Lightsail Managed Database (PostgreSQL) |
| Prod DB connectivity | Private — Lightsail same-region VPC private endpoint (`publicly_accessible = false`) |
| Dev DB connectivity | SSH local-port-forward through the `prism-backend` instance |
| Dev test target | The **same** production `prism` database (accepted risk: dev writes hit prod) |
| Test / CI DB | Postgres-only; ephemeral Postgres via testcontainers (needs docker) |
| Blob storage | Amazon S3 (`prism-data-519286399668`, private + versioning) |
| Blob backend for tests/offline | `LocalStorage` (filesystem) selected when `PRISM_BLOB_BUCKET` is unset |
| Existing data | Migrated one-time (SQLite rows → Postgres; on-disk files → S3) |

**AWS account:** `519286399668` (region `us-east-1`). Existing buckets:
`hackathon-519286399668-us-east-1-an` (organizer-provided source videos — not for app writes),
`prism-site-519286399668` (frontend), `prism-tfstate-519286399668` (TF state).
No app-data bucket exists yet → create `prism-data-519286399668`.

### Explicitly out of scope

- fx-cache stays on the local volume (cheap to regenerate; not worth durability).
- No horizontal scaling, read replicas, or multi-AZ DB. Single Lightsail managed DB.
- No change to the LLM gateway, CloudFront, or frontend deploy path.

## Architecture

```
prod:  api container ──(private endpoint, Lightsail VPC)──▶ Lightsail Managed Postgres
                     ──(boto3, instance AWS creds)────────▶ S3 prism-data
dev:   laptop ──▶ localhost:5432 ──(ssh -L)──▶ prism-backend instance ──▶ same Postgres
```

The DB and the S3 bucket are **separate Terraform resources** from the instance, so
replacing the instance leaves both untouched. After migration the instance holds only
the regenerable fx-cache → it is effectively stateless.

## Component design

### 1. Infra (Terraform, `infra/app/`)

- **`aws_lightsail_database.prism`** — `blueprint_id = "postgres_16"`,
  `bundle_id = "micro_2_0"`, `publicly_accessible = false`,
  `master_database_name = "prism"`, master username fixed, master password via
  `random_password` (stored in the S3-backed, encrypted tfstate).
- **`aws_s3_bucket.data`** = `prism-data-519286399668` — block all public access,
  versioning enabled (recover accidental deletes/overwrites), SSE (SSE-S3) default
  encryption.
- **`iam.tf`** — the instance currently gets read-only `prism-s3-reader`. Extend (or
  add a sibling policy) granting `s3:GetObject`, `s3:PutObject`, `s3:DeleteObject`,
  `s3:ListBucket` on `prism-data`. `deploy.yml` already injects these AWS creds into
  the instance `.env`; reuse that path.
- **`outputs.tf`** — add `db_endpoint`, `db_master_username`, `db_password` (sensitive),
  and `data_bucket`.

### 2. Deploy (`.github/workflows/deploy.yml`)

- Extend the instance `.env` written during deploy with:
  - `PRISM_DATABASE_URL=postgresql://<user>:<pw>@<db_endpoint>:5432/prism`
  - `PRISM_BLOB_BUCKET=prism-data-519286399668`
  - `PRISM_BLOB_REGION=us-east-1` (or reuse `AWS_DEFAULT_REGION`)
- No change to the frontend build/publish step.

### 3. Metadata: SQLite → Postgres

The DB access layer is already cleanly isolated in two files; only these change.

- **`backend/store/db.py`** — replace `sqlite3` with `psycopg` (v3) +
  `psycopg_pool.ConnectionPool`. Rewrite `_SCHEMA` with idiomatic Postgres types:
  - JSON columns (`clips.data`, `jobs.warnings`, `streamers.skills`) → `jsonb`
  - `streamers.rookie` → `boolean`
  - `*_at` timestamps → `timestamptz`
  - psycopg3 adapts `jsonb ↔ dict/list` and `boolean ↔ bool` automatically, removing
    most manual `json.dumps/loads` and `int(rookie)` conversions.
  - Drop the SQLite `PRAGMA`/WAL and the sqlite "lightweight migration" ALTER; the
    schema is created fresh in Postgres. Keep `init_schema()` idempotent
    (`CREATE TABLE IF NOT EXISTS`, `CREATE INDEX IF NOT EXISTS`).
- **`backend/store/repo.py`** — `Repo` takes a connection pool instead of a `db_path`.
  - Parameter placeholders `?` → `%s`.
  - `claim_next_job`: replace SQLite `BEGIN IMMEDIATE` + select/update with a single
    `SELECT ... FROM jobs WHERE status='queued' ORDER BY created_at
    FOR UPDATE SKIP LOCKED LIMIT 1` inside a transaction, then update to `running`.
  - `ON CONFLICT (id) DO UPDATE SET x = EXCLUDED.x` already works in Postgres — keep.
  - Public method signatures are unchanged, so routes/jobs callers do not change.
- **`backend/config.py`** — remove the `db_path` property; add `database_url`
  (from `PRISM_DATABASE_URL`). **Keep `data_dir`** — it still hosts the fx-cache and
  scratch temp dirs.
- **`backend/api/app.py` / `deps.py`** — open the pool in the FastAPI lifespan on
  startup, close on shutdown; run `init_schema` against the pool; inject the pool-backed
  `Repo` via `deps`. `reset_running_jobs()` still runs at startup.

### 4. Blobs: local files → S3

New storage abstraction, one interface with two implementations. Because the interface
is identical across backends (unlike SQL dialects), keeping a local implementation for
tests/offline carries no drift risk.

- **`backend/store/blobs.py`**
  - `Storage` protocol:
    - `put(key: str, local_path: Path) -> None`
    - `materialize(key: str) -> ContextManager[Path]` — yields a local temp path
      (downloads for S3, or returns the real path for local), cleans up on exit; this is
      what feeds ffmpeg/whisper, which require local paths.
    - `presigned_url(key: str, expires: int) -> str`
    - `exists(key) -> bool`, `delete(key) -> None`
  - `S3Storage` (boto3) and `LocalStorage` (filesystem under `data_dir`). Factory picks
    S3 when `PRISM_BLOB_BUCKET` is set, else Local.
  - **Key scheme:** `sessions/{session_id}/source.mp4`, `sessions/{session_id}/log.csv`,
    `renders/{clip_id}.mp4`, `transcripts/{sha256}.json`.

- **`backend/config.py`** — add `blob_bucket` (`PRISM_BLOB_BUCKET`) and
  `blob_region`. When unset → LocalStorage rooted at `data_dir`.

- **Touch points (materialize-to-temp):**
  - `backend/api/routes/sessions.py` (upload) — write the upload to a temp file, run
    ffprobe on it for duration, `put` it to `sessions/{sid}/source.mp4` (and the log),
    then store the **S3 key** in `session.video_path`. `video_path` semantics change from
    local path → storage key.
  - `backend/jobs/process.py` + `backend/asr/cache.py` — wrap ASR in
    `with storage.materialize(session.video_path) as v:`; transcript cache reads/writes
    `transcripts/{sha}.json` through storage. The sha is computed from the materialized
    file (same hashing as today).
  - `backend/jobs/render.py` — materialize the source key to temp, run the existing
    ffmpeg pipeline into a temp output, `put` it to `renders/{clip_id}.mp4`. Scratch dirs
    stay in a local temp dir.
  - `backend/api/routes/clips.py` (serve `GET /api/clips/{id}/video`) — return
    `RedirectResponse` to `storage.presigned_url("renders/{clip_id}.mp4")`. For
    `LocalStorage`, fall back to a `FileResponse` of the real path. (Streaming through the
    API remains a viable fallback if presigned redirect is undesirable behind CloudFront.)
  - `backend/render/fancytext.py` (fx-cache) — **unchanged**, stays local.

### 5. Developer connectivity

- **`scripts/dev/db-tunnel.sh`** — reads `terraform output` (from `infra/app`) for the
  DB private endpoint, the instance static IP, and the master credentials; opens
  `ssh -L 5432:<db-endpoint>:5432 ubuntu@<static-ip>`; prints the local
  `PRISM_DATABASE_URL=postgresql://<user>:<pw>@localhost:5432/prism` the developer
  should export. Blobs from a dev laptop use the instance AWS creds / the developer's
  own AWS profile against the same `prism-data` bucket.
- **`.env.example`** and **README** — document the tunnel + required env
  (`PRISM_DATABASE_URL`, `PRISM_BLOB_BUCKET`).

### 6. One-time data migration

- **`scripts/migrate/sqlite_to_pg.py`** — runs on (or with a copy pulled from) the
  instance:
  1. Open the old SQLite `prism.db`; for every `streamers/sessions/clips/jobs` row,
     insert into Postgres (transforming `video_path` from a local path to the S3 key).
  2. `aws s3 sync` (or per-file `put`) the on-disk `sessions/`, `renders/`,
     `transcripts/` into `prism-data` under the key scheme above.
  3. Idempotent / re-runnable (upserts, `--dry-run` first).
- Runbook: run before switching the instance `.env` over to Postgres + S3, verify row
  counts and a sample render fetch, then cut over.

### 7. Testing

- Replace SQLite temp-file fixtures with a session-scoped **testcontainers-postgres**
  fixture. Each test runs in a transaction rolled back at teardown (or truncates tables)
  for isolation.
  - Affected: `tests/conftest.py`, `tests/test_store_repo.py`,
    `tests/test_job_worker.py`, `tests/test_process_job.py`.
- Blob-touching tests use `LocalStorage` (no S3/minio needed) by leaving
  `PRISM_BLOB_BUCKET` unset.
- `pyproject.toml` — add `testcontainers[postgres]` and `psycopg[binary,pool]` (and
  `boto3` if not already present) to the appropriate dependency groups.
- CI (GitHub Actions) already has docker available for testcontainers.

## Outcome

| Data | After migration | Survives instance replacement? |
|---|---|---|
| streamers / sessions / clips / jobs | Lightsail Managed Postgres | ✅ |
| source video / log | S3 `prism-data` | ✅ |
| rendered clips | S3 `prism-data` | ✅ |
| transcripts | S3 `prism-data` | ✅ |
| fx-cache | local volume | ♻️ regenerable |

The instance becomes stateless: `user_data.sh` can change and the instance can be
replaced or destroyed without data loss.

## Risks / accepted trade-offs

- **Dev writes hit prod data** (chosen): any developer test against the tunneled DB
  mutates production `prism`. Mitigation is discipline / read-only intent; a separate
  `prism_dev` database was offered and declined.
- **Single managed DB, single region.** Durable against instance loss, not against a
  regional outage. Acceptable for current scale.
- **tfstate holds the DB master password.** tfstate is in the encrypted, private
  `prism-tfstate` bucket; access is limited to the deploy role and operators.
- **presigned URL redirect** exposes time-limited S3 URLs to clients. Acceptable; switch
  to API streaming if policy requires hiding the bucket.
```
