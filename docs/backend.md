# Backend design: database and classes (DRAFT)

> **Status: DRAFT** (2026-12-05, updated for the hosted design). Builds on [architecture.md](architecture.md) §5 (layers, LLM provider, model selection, jobs, data rules) and the data sketches in [explanation-pipeline.md](explanation-pipeline.md) §7, [test-pipeline.md](test-pipeline.md) §3 and [video-pipeline.md](video-pipeline.md). §9 lists what this doc changed in the other docs.

## 1. Decisions

| # | Decision | Reason |
|---|---|---|
| B1 | **The resource tables hold the domain state; the `jobs` table holds the execution details.** `topics.status` says *what the topic is* (`generating`, `ready`, `failed`). The job says *what happened in the run* (stage, stage outputs, error, attempt). The error text the learner sees comes from the job. | One fact in one place. Storing `error` on both (as the drafts did) lets them drift. The domain state can't be derived from jobs alone: a test's `not_started` / `in_progress` has no job. |
| B2 | **Derived state is computed by views, not stored.** Examples: a prerequisite's `open/linked/known`, the "busy" loading sign of a topic, the skipped concepts of a Q&A session (§4). | A stored copy of a derived value needs code at every write to keep it right. A view can't be stale. |
| B3 | **Views are read-only, and they hold no business decisions,** only derivations (joins, `CASE`, `EXISTS`). Every write goes through a service. | Keeps the rules in Python, where they are tested, and keeps SQL simple enough to read in a migration. |
| B4 | **Integer primary keys with `AUTOINCREMENT`.** | Readable URLs and small indexes. `AUTOINCREMENT` stops SQLite from reusing the ID of a deleted row, so a stale SSE event, browser cache entry or media folder can never point at a newer object. UUIDs would solve a multi-writer problem we don't have (one backend, one database). Guessable IDs are harmless because of the ownership check (B10). |
| B5 | **Foreign keys with `ON DELETE CASCADE` do all the deletion of child rows.** Jobs get real foreign keys to their target (§3.7), not a polymorphic `target_id`. | Deleting a topic (US-06) or closing a Q&A session (US-34) can't leave orphan rows, because the database cleans up and service code can't forget a step. |
| B6 | **No transaction is held across an LLM or sandbox call.** A stage reads its input, commits, calls out, then writes its output in a new short transaction. | SQLite has one writer. A transaction that waits 60 s for the model would block every other write in the app. |
| B7 | **Pipelines don't touch the database.** They get their inputs as arguments and save stage outputs through a `JobContext` (§6.4). Services load and store. | Pipelines can be tested with plain objects and fakes; resuming from a stage still works. |
| B8 | **No ORM-level polymorphism for test questions:** one `test_questions` table with nullable per-type columns and `CHECK` constraints. Per-type behaviour lives in Python strategy classes (§6.5). | Three fixed types with a few fields each. Joined-table inheritance adds a join to every read and gains nothing. |
| B9 | **Migrations run automatically at backend startup** (`alembic upgrade head`). | Deploying is `docker compose up -d --build`; no manual migration step to forget. One backend process: no migration race. |
| B10 | **Ownership is stored once: `topics.user_id`.** Videos, tests, Q&A sessions and jobs belong to a user through their topic; they get no `user_id` column of their own. Every repository method that reads learner data takes the `user_id` and joins to `topics`. Another user's object answers **404**, not 403. | One copy of the owner can't disagree with another. Everything a learner owns hangs off a topic already. 404 doesn't even reveal that the ID exists. |
| B11 | **Server-side sessions in the database** (`auth_sessions`), an opaque random token in an `HttpOnly`, `SameSite=Strict` cookie. No JWT. | Logout (US-41) must end the session at once, which a stateless JWT can't do without a block list, i.e. a session table anyway. The database is already there. `SameSite=Strict` also stops cross-site requests from carrying the cookie (CSRF). |
| B12 | **The model used is stored on the resource** that a learner-selected model produced (`topics.model`, `videos.model`, `tests.model`, chat answers). Helper-step models are only in `llm_calls`. | *Retry* must continue with the same model, and results must be traceable to the model that produced them, even after the learner changes their choice ([architecture.md](architecture.md) §5, model selection). |
| B13 | **Secrets never enter the database in plain form:** passwords are hashed (Argon2id), session tokens and invite codes are stored as SHA-256 hashes, API keys are encrypted (Fernet, key outside the database). | A copy of the database or a backup alone must not let anyone log in, register or spend a learner's API credit. |

## 2. SQLite setup

Set on **every** connection (SQLAlchemy `connect` event):

| Pragma | Value | Why |
|---|---|---|
| `foreign_keys` | `ON` | SQLite ignores foreign keys by default. Without it, B5 silently does nothing. |
| `journal_mode` | `WAL` | Readers don't block the writer: the SSE-triggered refetches keep working while a job writes. |
| `busy_timeout` | `5000` | A writer waits for the lock instead of failing at once. |
| `synchronous` | `NORMAL` | Safe with WAL, much faster than `FULL`. |

- **Write transactions start with `BEGIN IMMEDIATE`.** A deferred transaction that reads and then tries to write can get `SQLITE_BUSY` at the upgrade, and `busy_timeout` does not retry that case. Taking the write lock at the start avoids it.
- **Enums** are stored as text with a `CHECK` (`sqlalchemy.Enum(..., native_enum=False, create_constraint=True)`).
- **JSON** columns are `TEXT` with `CHECK (json_valid(col))`. Their shape is validated by Pydantic before writing.
- **Time:** UTC, stored as ISO-8601 text. The frontend formats it for display.
- **Alembic** uses `render_as_batch=True`, because SQLite can't `ALTER` most column changes. Views are created with `op.execute` and are excluded from autogenerate (`include_object`), because autogenerate doesn't understand views. **A migration that changes a column a view uses must drop and recreate the view.**

## 3. Tables

### ER overview

```mermaid
erDiagram
    users ||--o{ auth_sessions : has
    users ||--o| user_api_keys : has
    users ||--o| user_settings : has
    users |o--o| invites : "registered with"
    users ||--o{ topics : owns
    users |o--o{ llm_calls : "made by"
    topics ||--o{ prerequisites : "needs"
    topics |o--o{ prerequisites : "linked_topic"
    topics |o--o{ topics : "created_from"
    topics ||--o{ videos : has
    videos ||--o{ video_scenes : has
    topics ||--o{ tests : has
    tests ||--|{ test_questions : has
    test_questions ||--o| test_answers : "answered by"
    topics ||--o| chat_sessions : has
    chat_sessions ||--o{ chat_messages : has
    chat_messages ||--o{ chat_concepts : lists
    topics ||--o{ jobs : runs
    jobs |o--o{ llm_calls : made
```

Column notes: `PK` primary key, `FK→x (cascade|set null)` foreign key and its delete rule. Every table also has `created_at`; tables with mutable rows have `updated_at`.

### 3.0 Accounts: `users`, `auth_sessions`, `invites`, `user_api_keys`, `user_settings`

**`users`**

| Column | Type | Notes |
|---|---|---|
| `id` | int PK | |
| `username` | text, not null | As typed, for display. |
| `username_key` | text, **unique** | `username.strip().casefold()`: usernames are unique regardless of case (US-40). |
| `password_hash` | text | **Argon2id** (`argon2-cffi`), never the password. The library's encoded string holds the salt and parameters, so the parameters can be raised later and old hashes still verify (and are rehashed at the next login). |
| `last_login_at` | time, null | |

**`auth_sessions`**

| Column | Type | Notes |
|---|---|---|
| `id` | int PK | |
| `user_id` | FK→users (cascade), indexed | |
| `token_hash` | text, **unique** | SHA-256 of the cookie token. The token itself (32 random bytes, `secrets.token_urlsafe`) exists only in the cookie, so a copy of the database can't be used to log in. A fast hash is enough here: the token is random, not a password. |
| `expires_at` | time | Sliding expiry: 30 days after the last use (setting). |
| `last_seen_at` | time | Updated at most once per minute, so not every request writes to the database. |

- Logout deletes the row. Expired rows are deleted at startup and once a day.
- Cookie: `HttpOnly`, `Secure` (off only with `APP_ENV=development`, for `http://localhost`; §7), `SameSite=Strict`, `Path=/`.
- **Login throttling:** after 5 failed attempts for a username within 15 minutes, further attempts for it are refused for 15 minutes; also at most 20 failed attempts per client IP per 15 minutes, so one client can't try many usernames. In-memory counters; a restart resets them, which is acceptable for one backend process.
- A wrong username and a wrong password give the **same** error (US-01), and a password hash is verified even when the user doesn't exist, so the response time doesn't reveal which usernames exist.
- **Password reset:** there is no email. The owner sets a new password with `docker compose exec backend python -m app.cli reset-password <username>`.

**`invites`** (US-40)

| Column | Type | Notes |
|---|---|---|
| `id` | int PK | |
| `code_hash` | text, **unique** | SHA-256 of the invite code (B13). The code itself (`secrets.token_urlsafe(24)`) is printed once by `create-invite`, inside the link `https://<domain>/register?invite=<code>`. |
| `note` | text, null | Optional reminder for the owner ("for Anna"); `create-invite --note`. |
| `expires_at` | time | Default 7 days after creation. |
| `used_by_user_id` | FK→users (set null), null | |
| `used_at` | time, null | |

- **An invite is used once.** Registration checks and marks it in the same write transaction as creating the user (`BEGIN IMMEDIATE`, §2), so two people can't use one link at the same time.
- An unknown, expired or used code gives the same message (US-40), so the response doesn't tell which case it was.
- Used and expired invites are deleted after 30 days by the daily cleanup; they are only needed to see who registered with which invite.
- CLI: `create-invite [--note] [--days N]`, `list-invites` (open invites with note and expiry; never the code, which isn't stored), `revoke-invite <id>`.

**`user_api_keys`** (US-43, US-44): one row per learner in v1.

| Column | Type | Notes |
|---|---|---|
| `user_id` | PK, FK→users (cascade) | One key per learner. Several keys (one per provider) would be a later change of the PK to `(user_id, provider)`. |
| `provider` | text | A provider id from the config (`openai`; in dev also `claude-shim`). Chosen by the learner, not guessed from the key prefix. |
| `key_encrypted` | blob | Fernet token of the key, encrypted with `APP_ENCRYPTION_KEY` from `.env` (B13). |
| `key_last4` | text | Shown in the settings page ("sk-…a1b2"), so the learner can tell which key is saved. |
| `status` | enum `valid` \| `invalid` \| `quota_exceeded` | The last result of a verification or a real call; the starting point of the learner's in-memory LLM status after a restart. |
| `verified_at` | time | |

- **Saving verifies first:** `GET /v1/models` with the new key (free). An invalid key is not saved, and the old one stays.
- The decrypted key exists only in memory, inside the provider client of one job or request (§6.2). It is never logged, never returned by the API and never sent to the sandbox.

**`user_settings`** (US-46): one row per learner, created with the user.

| Column | Type | Notes |
|---|---|---|
| `user_id` | PK, FK→users (cascade) | |
| `small_tasks_model` | text, null | Default for validation, extraction, concept check, suggestions. Null = the catalog default for the key's provider. |
| `checking_model` | text, null | Default for MC solver, theory checker, judge, V5 visual review. Null = catalog default. |
| `last_models` | JSON, default `{}` | The learner's last choice per config panel (`explanation`, `video`, `test`, `chat`), used to preselect the dropdowns. |

A model id is checked against the catalog and the learner's provider when it is saved; a model that later disappears from the catalog falls back to the catalog default, with a note in the settings page.

**Deleting an account** (US-45): `DELETE /api/me` with the password, or the owner's `delete-user <username>`. Cancel all the learner's jobs (and await), delete the `users` row (the cascade removes sessions, key, settings, topics and everything below them), commit, then delete the learner's video folders. `llm_calls` rows keep their numbers with `user_id` set to null.

### 3.1 `topics`

| Column | Type | Notes |
|---|---|---|
| `id` | int PK | |
| `user_id` | FK→users (cascade), not null | The owner (B10). Deleting an account deletes all its data. |
| `title` | text, not null | Normalized at creation (stage 0); the learner can rename it (US-05). |
| `match_key` | text, not null, indexed | `match_key(title)` ([explanation-pipeline.md](explanation-pipeline.md) §6). Rewritten by the service on rename. A stored column, because the function (strip punctuation, collapse whitespace) can't be expressed as a SQLite index expression. **Not unique:** the learner may make two topics with the same name, because a new topic is the way to get a different explanation (US-18). Matching picks the learner's newest one **whatever its status**, so a `generating` or `failed` topic of that name opens too (with its loading sign or *Retry*) instead of a duplicate being created. It never looks at other users' topics. |
| `detail_level` | enum `refresh` \| `from_the_beginning` | |
| `user_prompt` | text, null | |
| `explanation_md` | text, null | Null until stage 3 finishes; then written once, never changed (US-18). |
| `status` | enum `generating` \| `ready` \| `failed` | |
| `explanation_unlocked` | bool, default false | **Stored, not derived**, because unlocking is sticky: if a linked prerequisite topic is deleted later, the explanation must not lock again. Set by the service (§6.6). |
| `created_from_topic_id` | FK→topics (set null) | The topic whose prerequisite opened this one (US-14, US-17). |
| `model` | text | The learner-selected model for stage 1 (B12). |
| `prompt_version` | text, null | Prompt set that produced the explanation. The helper-step models are in `llm_calls` (§3.8). |

Indexes: `(user_id, created_at DESC)` for the sidebar, `(user_id, match_key)` for matching. Both start with `user_id`, because every query is per learner.

`created_from_topic_id` and `prerequisites.linked_topic_id` always point to a topic of the **same** user. SQLite can't express that as a constraint, so `TopicService` checks it when it sets them; nothing else sets them.

### 3.2 `prerequisites`

| Column | Type | Notes |
|---|---|---|
| `id` | int PK | |
| `topic_id` | FK→topics (cascade) | The topic that needs it. |
| `position` | int | Order from stage 3. Unique with `topic_id`. |
| `title`, `match_key` | text | `match_key` unique with `topic_id` (stage 3 already removes duplicates; this enforces it). |
| `reason` | text | Stored for debugging; not shown in v1. |
| `linked_topic_id` | FK→topics (set null), indexed | Set when the prerequisite became a link (US-14). |
| `is_known` | bool, default false | Marked as known (US-15). |
| `link_deleted_at` | time, null | Set when the linked topic is deleted (US-42). The FK sets `linked_topic_id` to null at the same moment. |

**No `state` column** (the draft had `state = open|linked|known`): the state is derived in `v_prerequisite` (§4) from the three facts above. A stored state would be a fourth copy that must be kept in step with them.

**Why `link_deleted_at` is needed:** after the linked topic is deleted, the FK leaves only `linked_topic_id = null`, which looks exactly like a prerequisite that was never linked, and that one would be clickable again. US-42 says it must not be clickable and must show *"The linked topic was deleted."*, so the fact "it was linked once" has to be stored. `TopicService.delete` sets it in the same transaction as the delete (§6.6). A database trigger could do it too, but then one rule of topic deletion would live in SQL and the rest in the service (B3); there is only one code path that deletes topics.

### 3.3 `videos` and `video_scenes`

**`videos`**

| Column | Type | Notes |
|---|---|---|
| `id` | int PK | |
| `topic_id` | FK→topics (cascade), indexed | |
| `user_prompt` | text, null | |
| `status` | enum `queued` \| `generating` \| `ready` \| `failed` | `queued`: requested at setup (US-11), waiting until the explanation is **shown** (`topics.explanation_unlocked`), not only generated. |
| `plan_json` | JSON, null | Output of V1. |
| `file_path`, `srt_path` | text, null | Relative to the media volume: `videos/<id>/video.mp4`. |
| `duration_s` | real, null | |
| `model` | text | The learner-selected model for V1–V4 (B12). |
| `prompt_version` | text, null | |

- **One active video per learner (US-21, across all topics; decided by the owner 2026-12-05).** "Active" = `queued` or `generating`. `VideoService` checks it inside the `BEGIN IMMEDIATE` write transaction that inserts a video (request, US-11 setup) or restarts one (*Retry*): no video of the learner's topics is active, otherwise `409` naming that topic. A partial unique index can't express it, because videos have no `user_id` (B10), and adding one only for this would be a second copy of the owner. The check is still race-free: `BEGIN IMMEDIATE` takes SQLite's single write lock *before* the check, so two requests can't both pass it. As a database-level guard for the per-topic case, `CREATE UNIQUE INDEX ux_video_active ON videos(topic_id) WHERE status IN ('queued','generating')` stays.
- **Cancel deletes the row** (and its media folder). No user story shows cancelled videos, and a cancelled video has nothing to retry.

**`video_scenes`** (one row per planned scene)

| Column | Type | Notes |
|---|---|---|
| `id` | int PK | |
| `video_id` | FK→videos (cascade) | |
| `idx` | int | Unique with `video_id`. |
| `start_state_json`, `storyboard_json` | JSON, null | Computed state (code) and V2 output. |
| `code` | text, null | Latest V3/V4 code. |
| `status` | enum `planned` \| `described` \| `coded` \| `rendered` \| `failed` | |
| `code_attempts` | int, default 0 | Fresh V3 code generations, ≤ 2 ([video-pipeline.md](video-pipeline.md) step 4). |
| `fix_attempts` | int, default 0 | V4 fixes since the last V3, ≤ 3. *Retry* of a failed video resets both counters of its failed scenes; finished scenes are kept. |
| `last_error` | text, null | The last error report, for debugging. |
| `final_path` | text, null | The scene's final render, stored by the backend under `videos/<video_id>/scenes/` from the sandbox's response (§3.6). Draft renders and frames are not kept: they are only needed inside the render-and-fix loop. |

**Why a table, when the explanation and test jobs keep their stage outputs as JSON on the job:** scenes are coded and rendered **in parallel** and each takes minutes. Every scene must be saved as soon as it is done, so that a retry redoes only the failed scenes. Parallel tasks writing one JSON blob would need read-modify-write locking; one row per scene doesn't. It also makes the fix rate per scene queryable for the evaluation set.

### 3.4 `tests`, `test_questions`, `test_answers`

**`tests`**

| Column | Type | Notes |
|---|---|---|
| `id` | int PK | |
| `topic_id` | FK→topics (cascade), indexed | |
| `mode` | enum `practice` \| `exam` | |
| `difficulty` | enum `easy` \| `medium` \| `hard` | |
| `question_types` | JSON list | Non-empty subset of the three types (validated in Pydantic). |
| `user_prompt` | text, null | |
| `status` | enum `generating` \| `not_started` \| `in_progress` \| `evaluating` \| `evaluated` \| `generation_failed` \| `evaluation_failed` | [test-pipeline.md](test-pipeline.md) §3. `in_progress` is set when the test is opened (`POST /open`), in **both** modes (§6.6). |
| `score` | int, null | 0–5, set on `evaluated`. |
| `model` | text | The learner-selected generator model (P1/P2, B12). Solver and judge models are in `llm_calls`. |
| `prompt_version` | text, null | |
| `last_heartbeat_at` | time, null | Last sign of life from the open test page; used to detect a closed browser (§6.6). |
| `evaluated_at` | time, null | |

**`test_questions`**: written **once**, at step 5 (Finalize). Drafts and failed questions live only in the job's stage outputs, so a `generating` test has no question rows.

| Column | Type | Notes |
|---|---|---|
| `id` | int PK | |
| `test_id` | FK→tests (cascade) | |
| `position` | int 0–4 | Unique with `test_id`. |
| `type` | enum `multiple_choice` \| `numerical` \| `theoretical` | |
| `objective`, `stem` | text | |
| `options` | JSON, null | MC: 4 strings, **after** shuffling. |
| `correct_index` | int, null | MC. |
| `distractor_notes` | JSON, null | MC. |
| `solution_code` | text, null | Numerical. |
| `answer_value` | real, null | Numerical: the sandbox result, the key. |
| `decimals` | int, null; `abs_tol`, `rel_tol` real, null | Numerical. |
| `reference_answer` | text, null; `rubric` JSON, null | Theoretical. |

`CHECK` constraints per type, e.g. `type <> 'multiple_choice' OR (options IS NOT NULL AND correct_index BETWEEN 0 AND 3)`, and the same for the required fields of the other two types.

**`test_answers`**: one row per **answered** question. Clearing an answer deletes the row, so "unanswered" has one meaning.

| Column | Type | Notes |
|---|---|---|
| `question_id` | PK, FK→test_questions (cascade) | 1 : 0..1 with the question. |
| `choice_index` | int, null | MC. |
| `text` | text, null | Numerical (raw input, parsed only at evaluation, so `0,5` and `1/2` are kept as typed) and theoretical. |
| `is_correct` | bool, null | Set by evaluation. |
| `judge_points` | JSON, null; `judge_justification` text, null | Theoretical. |

**Why answers are a separate table and not columns on the question:** the two have different writers and lifecycles. The generation pipeline writes the question once; the learner rewrites the answer many times. `PUT /answers` then only touches `test_answers`, and the question rows (with the keys) are never written after Finalize.

Unanswered questions get no row; evaluation counts them as wrong (US-29), and the result view shows them as "not answered".

### 3.5 `chat_sessions`, `chat_messages`, `chat_concepts`

**`chat_sessions`**: `id`, `topic_id` (FK→topics cascade, **unique**: one per topic, US-34). No `skipped_concepts[]` column; see `v_chat_skipped_concept` (§4).

**`chat_messages`**

| Column | Type | Notes |
|---|---|---|
| `id` | int PK | |
| `session_id` | FK→chat_sessions (cascade) | Index `(session_id, id)`: the chat is read in order. |
| `role` | enum `user` \| `assistant` | |
| `kind` | enum `question` \| `explain_request` \| `answer` \| `concept_check` | `explain_request` = a US-31 message. |
| `status` | text with a per-kind `CHECK` | Learner messages: `pending` → `waiting` (concepts listed, US-35) → `answered` \| `failed`. Answers: `held` \| `visible`. Concept checks: `shown`. |
| `content` | text | For `explain_request` the full T1 text the model gets ([test-pipeline.md](test-pipeline.md) §8.7). |
| `display_text` | text, null | The collapsed line, e.g. "Explain question 3". |
| `reply_to_id` | FK→chat_messages (cascade), null | Answer and concept check → their question. |
| `test_question_id` | FK→test_questions (set null), null | Source of an `explain_request`. |
| `model` | text, null | On learner messages: the model selected for the answer (B12). |
| `prompt_version` | text, null | On answers. |

**The answer is generated before the concept check and held**, not regenerated after *Continue*. The concept check has to read the answer to know which concepts it uses (US-35: the answer is checked *before* it is shown). When concepts are found, the answer is saved with `status = held` and never returned by the API. *Continue* only flips it to `visible`: no second LLM call, and the learner gets the answer that was checked.

**`chat_concepts`**: the buttons of one concept check (US-35/36).

| Column | Type | Notes |
|---|---|---|
| `id` | int PK | |
| `message_id` | FK→chat_messages (cascade) | The `concept_check` message. |
| `position`, `title`, `match_key` | | |
| `started_topic_id` | FK→topics (set null), null | Set when the learner started generating it as a topic: the button becomes non-clickable (US-36). |

### 3.6 Media files (not a table)

Files live on the media volume under **`videos/<video_id>/`** (the scenes' final renders, the final video, `.srt`). The database stores paths relative to the volume.

- **Only the backend mounts the media volume.** The sandbox has no volume ([architecture.md](architecture.md) D8): it returns rendered files in its HTTP responses, and the backend writes them here. For assembly the backend sends the scene files back to the sandbox. So code rendered for one learner never has access to another learner's videos.

- Delete order: commit the row deletion first, then remove the folder. A crash in between leaves an orphan folder, never a row pointing to a missing file.
- On startup, `MediaStore.sweep_orphans()` removes folders whose video ID has no row.
- **Videos are served by the backend, not by Caddy directly**: `GET /media/videos/{id}/video.mp4` checks the session and that the video's topic belongs to the user (B10), then returns a `FileResponse` (Starlette answers HTTP Range requests, which the player needs for seeking). If Caddy served the volume itself, anyone could fetch any learner's video by guessing its ID, even without logging in.

### 3.7 `jobs`

| Column | Type | Notes |
|---|---|---|
| `id` | int PK | |
| `kind` | enum `explanation` \| `video` \| `test_generation` \| `test_evaluation` \| `chat_answer` | |
| `topic_id` | FK→topics (cascade), not null | Every job belongs to a topic. |
| `video_id` | FK→videos (cascade), null | Set for `video`. |
| `test_id` | FK→tests (cascade), null | Set for the two test kinds. |
| `chat_message_id` | FK→chat_messages (cascade), null | Set for `chat_answer` (the learner's message). |
| `status` | enum `queued` \| `running` \| `succeeded` \| `failed` \| `cancelled` | |
| `stage` | text, null | Current or failed stage, e.g. `explanation.write`. |
| `stage_outputs` | JSON, default `{}` | Stage name → validated output. Cleared on success (it is only needed for resume). |
| `error_kind`, `error_message` | text, null | `error_message` is the text shown to the learner. |
| `attempt` | int, default 1 | |
| `started_at`, `finished_at` | time, null | |

- `CHECK` that exactly the target column of the `kind` is set (e.g. `kind <> 'video' OR video_id IS NOT NULL`).
- **A video requested at setup (US-11) has no job row while it waits** for the unlock (`videos.status = queued`). `VideoService.start_queued` creates the job. Otherwise the startup recovery, which resubmits `queued` jobs, would start the video before the explanation is shown.
- **One job row per resource and kind.** *Retry* re-queues the same row (`attempt + 1`), so the stage outputs to resume from are already there. Partial unique indexes enforce it: `UNIQUE(topic_id) WHERE kind='explanation'`, `UNIQUE(video_id) WHERE kind='video'`, `UNIQUE(test_id, kind) WHERE test_id IS NOT NULL`, `UNIQUE(chat_message_id) WHERE kind='chat_answer'`.
- Index `(status)` for the startup recovery.

**Why real foreign keys instead of `target_type` + `target_id`:** with the polymorphic pair, the database can't cascade, so cancelling a video or closing a chat would need extra delete code in every service, and a missed one leaves orphan jobs. Four nullable columns plus one `CHECK` cost nothing.

### 3.8 `llm_calls`

One row per provider call, written by the provider wrapper (§6.2). This is the measuring instrument for "choose models by measuring cost per step" ([architecture.md](architecture.md) §5).

| Column | Type | Notes |
|---|---|---|
| `id` | int PK | |
| `job_id` | FK→jobs (set null), null | Null for calls outside a job (stage 0 validate, suggestions). **Set null, not cascade:** usage statistics survive deleting the topic. |
| `user_id` | FK→users (set null), null | Who caused the call. Stored directly (an exception to B10), because calls outside a job have no topic. Gives the usage per learner, which a learner may want to know since it is their own API bill. |
| `step` | text | e.g. `explanation.write`, `test.judge`, `video.fix`. |
| `provider`, `model`, `prompt_version` | text | |
| `input_tokens`, `output_tokens` | int, null | |
| `cost_usd` | real, null | Tokens × the catalog price at the time of the call; null if the catalog has no price for the model. Stored, because prices change. |
| `latency_ms` | int | |
| `outcome` | enum `ok` \| `schema_error` \| `timeout` \| `rate_limited` \| `quota_exceeded` \| `key_invalid` \| `unreachable` \| `error` | |
| `request_json`, `response_text` | text, null | **Only when `LLM_LOG_PAYLOADS=true`, which the backend refuses to start with in production** ([architecture.md](architecture.md) §5, Data rules). In production these columns would hold the learners' content; in dev they make prompt debugging possible. |

Index `(step, created_at)`.

### 3.9 What has no table

| Thing | Where it lives | Why |
|---|---|---|
| LLM status per learner | In memory (`LLMStatusTracker`), started from `user_api_keys.status` | [architecture.md](architecture.md) §5: updated by every call, key check and automatic re-check; `rate_limited` and `provider_unreachable` are momentary and not worth storing. |
| Model catalog | `backend/config/models.toml`, loaded at startup | Changes with releases, not at runtime; reviewed in git like code. |
| Topic suggestions (US-08) | In-memory cache keyed by user ID and a hash of that user's 20 newest titles; starter topics are a static list in config | One small LLM call when the history changes. Losing the cache on restart costs one call. |
| Server settings (limits, providers, paths) | `.env` / `pydantic-settings` | The owner edits config files; there is no admin page. |
| Failed-login counters | In memory (§3.0) | A restart resetting them is acceptable for one backend process. |

## 4. Views

All views are read-only, mapped as SQLAlchemy classes on a separate `ViewBase` (so `create_all` and autogenerate skip them), and created in migrations.

### `v_topic_summary`: sidebar and topic header (US-02, US-03, US-04, US-11, US-20, US-26)

```sql
CREATE VIEW v_topic_summary AS
SELECT t.id, t.user_id, t.title, t.match_key, t.status, t.explanation_unlocked, t.created_at,
       t.status = 'generating' AS explanation_busy,
       EXISTS (SELECT 1 FROM videos v WHERE v.topic_id = t.id
               AND v.status IN ('queued','generating')) AS video_active,
       EXISTS (SELECT 1 FROM videos v WHERE v.topic_id = t.id
               AND (v.status = 'generating'
                    OR (v.status = 'queued' AND t.status = 'generating'))) AS video_busy,
       EXISTS (SELECT 1 FROM tests s WHERE s.topic_id = t.id
               AND s.status IN ('generating','evaluating')) AS test_busy
FROM topics t;
```
The sidebar's loading sign is `explanation_busy OR video_busy OR test_busy`. `video_active` (a video `queued` or `generating`, whatever the explanation does) is not a loading sign: the frontend reads it from the topic list to disable *Generate new* video on every topic while one is active, and to name that topic in the tooltip (US-21, one video per learner). **A queued video counts as busy only while the explanation is being generated.** Once the explanation is ready but not yet shown, the video waits for the learner, not for the system; a loading sign then would spin with nothing running (US-03). The topic page shows it as "starts when the explanation is shown" from `videos.status`. The topic page uses the separate flags for the loading signs on the *Video* and *Test* buttons. Search (US-04) is `WHERE user_id = :me AND title LIKE :q ORDER BY created_at DESC`. Every view that holds learner data carries `user_id` (or a topic ID the repository joins on), so the B10 filter can always be applied. A few hundred titles need no full-text index.

### `v_prerequisite`: derived state (US-13 – US-16, US-42)

```sql
CREATE VIEW v_prerequisite AS
SELECT p.id, p.topic_id, p.position, p.title, p.match_key, p.reason,
       CASE WHEN p.linked_topic_id IS NOT NULL THEN 'linked'
            WHEN p.link_deleted_at IS NOT NULL THEN 'link_deleted'
            WHEN p.is_known THEN 'known'
            ELSE 'open' END AS state,
       p.linked_topic_id,
       lt.title AS linked_topic_title     -- current title, so renames show up (US-05)
FROM prerequisites p
LEFT JOIN topics lt ON lt.id = p.linked_topic_id;
```

| State | UI | Counts as handled for unlock (US-16) |
|---|---|---|
| `open` | clickable button | no |
| `linked` | link to the topic | yes |
| `known` | label | yes |
| `link_deleted` | label + *"The linked topic was deleted."* (US-42) | yes |

`link_deleted` comes before `known` in the `CASE`: the deleted-link note is the more recent fact. The frontend only reads `state`; it doesn't combine the columns itself.

### `v_topic_lineage`: breadcrumb (US-17)

```sql
CREATE VIEW v_topic_lineage AS
WITH RECURSIVE chain(topic_id, ancestor_id, depth) AS (
    SELECT id, created_from_topic_id, 1 FROM topics WHERE created_from_topic_id IS NOT NULL
    UNION ALL
    SELECT c.topic_id, t.created_from_topic_id, c.depth + 1
    FROM chain c JOIN topics t ON t.id = c.ancestor_id
    WHERE t.created_from_topic_id IS NOT NULL AND c.depth < 20
)
SELECT topic_id, ancestor_id, depth FROM chain;
```
No cycles are possible: `created_from_topic_id` always points to a topic that existed before. The depth cap is only a guard.

**The breadcrumb's main source is the frontend** (decided, §10): it keeps the path the learner actually clicked through. This view is the fallback after a page reload or when a topic is opened from the sidebar.

### `v_test_summary`: the test list window (US-25)

```sql
CREATE VIEW v_test_summary AS
SELECT s.id, s.topic_id, s.mode, s.difficulty, s.status, s.score, s.created_at,
       (SELECT COUNT(*) FROM test_answers a JOIN test_questions q ON q.id = a.question_id
        WHERE q.test_id = s.id) AS answered_count
FROM tests s;
```
The *Start* / *Continue* / *In progress* (exam) / *View result* label is mapped from `status` and `mode` in the API schema, not in the view (B3: it is presentation).

### `v_test_question_public`: questions without keys (answer secrecy)

```sql
CREATE VIEW v_test_question_public AS
SELECT id, test_id, position, type, stem, options FROM test_questions;
```
The "take a test" endpoints read **only** this view. The key columns (`correct_index`, `answer_value`, `solution_code`, `reference_answer`, `rubric`, `distractor_notes`) are physically absent, so a mistake in a response schema can't leak them. It is a second line of defence next to the separate response schemas and the API test ([architecture.md](architecture.md) §5, Data rules).

### `v_chat_skipped_concept`: concepts not to ask about again (US-37)

```sql
CREATE VIEW v_chat_skipped_concept AS
SELECT DISTINCT q.session_id, c.match_key
FROM chat_concepts c
JOIN chat_messages cc ON cc.id = c.message_id          -- the concept_check message
JOIN chat_messages q  ON q.id = cc.reply_to_id          -- the learner's message
WHERE q.status = 'answered';
```
A learner message that had a concept check and is now `answered` was continued, so its listed concepts count as skipped. Nothing else has to be stored.

### `v_topic_incoming_link`: who links to a topic (US-06 warning)

```sql
CREATE VIEW v_topic_incoming_link AS
SELECT p.linked_topic_id AS topic_id, t.id AS from_topic_id, t.title AS from_topic_title
FROM prerequisites p JOIN topics t ON t.id = p.topic_id
WHERE p.linked_topic_id IS NOT NULL;
```
The delete confirmation (US-06) lists these topics. The same query tells `TopicService.delete` which prerequisite rows get `link_deleted_at`.

### `v_llm_usage`: cost per step (model selection)

```sql
CREATE VIEW v_llm_usage AS
SELECT step, model, prompt_version,
       COUNT(*) AS calls,
       SUM(outcome <> 'ok') AS failures,
       SUM(input_tokens) AS input_tokens, SUM(output_tokens) AS output_tokens,
       SUM(cost_usd) AS cost_usd,
       AVG(latency_ms) AS avg_latency_ms
FROM llm_calls GROUP BY step, model, prompt_version;
```
For the developer only (a SQL client or a dev endpoint); not part of the learner API. This is how the catalog defaults are chosen: cost and failure rate per step and model on the evaluation set.

**Not a view:** "can the explanation be unlocked automatically" (no prerequisite is `open`). It is a decision with a side effect (setting `explanation_unlocked`), so it lives in `TopicService` (§6.6), which reads `v_prerequisite`.

## 5. Package layout

[architecture.md](architecture.md) §8 extended with `domain/`, `container.py` and the module names.

```
backend/src/app/
├── main.py              # FastAPI app, lifespan (startup/shutdown, §7)
├── config.py            # Settings (pydantic-settings): providers, limits, paths, secrets
├── container.py         # AppContainer: builds and wires every object (composition root)
├── domain/              # pure logic, no I/O; used by services AND pipelines
│   ├── enums.py         # TopicStatus, TestStatus, QuestionType, JobKind, ...
│   ├── transitions.py   # allowed status transitions per resource
│   ├── titles.py        # match_key()
│   ├── test_mix.py      # plan the per-type question counts
│   ├── numeric.py       # parse learner numbers ("0,5", "1/2"), tolerance check
│   └── errors.py        # DomainError, NotFound, Conflict, InvalidState, NotAuthenticated, NeedsClarification
├── db/
│   ├── database.py      # engine, pragmas, BEGIN IMMEDIATE, session factory
│   ├── models.py        # ORM tables (§3)
│   ├── views.py         # read-only view classes (§4)
│   ├── uow.py           # UnitOfWork
│   └── repositories/    # users.py, invites.py, keys.py, topics.py, videos.py, tests.py, chat.py, jobs.py, llm_calls.py
├── llm/
│   ├── types.py         # Message, Prompt, Usage, LLMStatus, StepId
│   ├── errors.py        # LLMError hierarchy
│   ├── provider.py      # OpenAICompatProvider (the one provider class)
│   ├── catalog.py       # ModelCatalog (models.toml), ProviderConfig
│   ├── vault.py         # KeyVault (Fernet encrypt/decrypt)
│   ├── factory.py       # LLMFactory: user + step (+ model) → StepLLM
│   ├── step.py          # StepLLM (retries, validation, logging, status)
│   ├── limits.py        # per-learner and global concurrency limits
│   └── status.py        # LLMStatusTracker (per learner)
├── sandbox/client.py    # SandboxClient protocol + HttpSandboxClient
├── prompts/             # templates + manifest.toml per pipeline; library.py (PromptLibrary)
├── events/bus.py        # Event, EventBus
├── jobs/
│   ├── runner.py        # JobRunner
│   └── context.py       # JobContext
├── pipelines/
│   ├── shared/concepts.py                     # ConceptExtractor (stage 3 + US-35)
│   ├── explanation/  validate.py write.py checks.py pipeline.py
│   ├── test/         generate.py verify.py question_types.py evaluate.py pipeline.py
│   ├── video/        plan.py storyboard.py state.py codegen.py checks.py render.py pipeline.py
│   └── chat/         history.py answer.py pipeline.py
├── services/            # auth.py account.py models.py topics.py videos.py tests.py chat.py
│                        # suggestions.py media.py exam_watch.py (ExamWatcher) maintenance.py (backups, cleanup)
├── cli.py               # create-invite, list-invites, revoke-invite, reset-password, delete-user (§3.0)
└── api/
    ├── deps.py          # container access, current_user (session cookie → User)
    ├── errors.py        # DomainError / LLMError → {"error": {kind, message}}
    ├── schemas/         # request/response models per area
    └── routers/         # auth.py me.py models.py topics.py videos.py tests.py chat.py media.py events.py llm.py health.py
```

**Why `domain/`:** rules such as `match_key`, the test mix and numeric parsing are used by both services and pipelines. In `services/` they would make pipelines depend upwards; in `pipelines/` services would import pipeline internals for a pure function.

## 6. Classes

### 6.1 Dependencies between layers

```mermaid
flowchart TD
    API["api/ (routers, schemas)"] --> SVC["services/"]
    SVC --> PIPE["pipelines/"]
    SVC --> JOBS["jobs/ (JobRunner, JobContext)"]
    SVC --> DB["db/ (UnitOfWork, repositories, views)"]
    SVC --> EVT["events/ (EventBus)"]
    PIPE --> LLM["llm/ (StepLLM)"]
    PIPE --> SB["sandbox/ (SandboxClient)"]
    PIPE --> PR["prompts/ (PromptLibrary)"]
    PIPE --> CTX["JobContext (interface only)"]
    LLM --> DB
    LLM --> EVT
    DOM["domain/ (pure)"]
    SVC --> DOM
    PIPE --> DOM
    DB --> DOM
```

- Arrows point down only. **`jobs/` knows nothing about job kinds:** a service submits its own coroutine to the runner (§6.4). So services → jobs, and jobs never call back into a named service. This is what removes the cycle "service starts job → job finishes → job updates service".
- `llm/` writes to `db/` only through `LlmCallRepository` (logging) and to `events/` only for the status. Both are infrastructure, not business state.

### 6.2 LLM layer

```mermaid
classDiagram
    class ModelCatalog {
        +providers: dict~id, ProviderConfig~
        +models: list~ModelInfo~
        +get(model_id) ModelInfo
        +default_for(provider, tier) ModelInfo
        +available(provider, key_model_ids) list~ModelInfo~
    }
    class KeyVault {
        +encrypt(key) bytes
        +decrypt(token) str
    }
    class LLMFactory {
        +for_step(user, step, model?) StepLLM
        +for_key(provider, key) OpenAICompatProvider
    }
    class OpenAICompatProvider {
        -client: openai.AsyncOpenAI
        +chat(model, prompt, schema?, settings) RawResult
        +list_models() list~str~
    }
    class StepLLM {
        +step: StepId
        +model: ModelInfo
        +generate(prompt) str
        +generate_structured(prompt, schema: type~T~) T
    }
    class LLMLimits {
        +acquire(user_id) "per-learner + global"
    }
    class LLMStatusTracker {
        +get(user_id) LLMStatus
        +report(user_id, outcome)
    }
    LLMFactory --> ModelCatalog
    LLMFactory --> KeyVault
    LLMFactory --> UserKeyRepository
    LLMFactory ..> OpenAICompatProvider : creates
    LLMFactory ..> StepLLM : creates
    StepLLM o-- OpenAICompatProvider
    StepLLM --> LLMLimits
    StepLLM --> LLMStatusTracker : every call
    StepLLM --> LlmCallRepository : log
    LLMStatusTracker --> EventBus : llm.status (to that learner)
```

- **One provider class, `OpenAICompatProvider`**, around `openai.AsyncOpenAI(base_url, api_key, max_retries=0, timeout=...)`. It turns a `Prompt` into Chat Completions messages, adds `response_format` (strict `json_schema`) for structured output, sends only the settings the catalog says the model accepts (`temperature` or `reasoning_effort`), and maps the SDK's errors to `LLMError`. Dev and production differ only in the `ProviderConfig` (`base_url`) and the key ([architecture.md](architecture.md) D5, D6).
- **`LLMFactory.for_step(user, step, model?)` is the only way to get an LLM.** It resolves the model (the learner's selection stored on the resource for critical steps; `user_settings` or the catalog default for helper steps; architecture §5 table), loads and decrypts the learner's key, and returns a `StepLLM` bound to one learner, one step and one model. Pipelines receive `StepLLM` objects and never see a key, a provider or a model choice.
- **`StepLLM` holds the call handling,** written once for every provider: the per-learner and global concurrency limits (`LLMLimits`), the timeout, the one retry rule of [architecture.md](architecture.md) §5 (timeout / rate limit / `5xx`: up to 3 retries with backoff; schema error: 1 retry; never `key_invalid` or `quota_exceeded`, which can't fix themselves), Pydantic validation of structured output, the `llm_calls` row with tokens and cost, and the status report.
- **`StepLLM.generate_structured` returns the Pydantic object** (validated). The JSON schema sent to the provider is generated from the same Pydantic model and checked at startup against the strict-mode subset ([architecture.md](architecture.md) §5), so a schema the provider would reject fails at startup, not in a learner's job.
- **The key is decrypted per job, not cached.** The provider client lives as long as the job or request that created it. A key the learner replaces or deletes is therefore never used again by new work; a running job keeps the key it started with.
- **`for_key(provider, key)`** is used by `AccountService` to verify a new key (`list_models()`) before it is saved, and by `ModelService` to list the models a key can use.
- **The job ID and step reach the call log through a `contextvars.ContextVar`**, set by `JobContext`. Passing `job_id` through every pipeline function signature only for logging would clutter all of them.
- **`LLMStatusTracker`** keeps one status per learner in memory, starting from `user_api_keys.status` after a restart, and sends an `llm.status` event to that learner when it changes. `key_invalid` and `quota_exceeded` are also written back to `user_api_keys.status`.
- **Re-checks** ([architecture.md](architecture.md) §5, US-39): for a learner in `rate_limited` or `provider_unreachable` with an open SSE connection, the tracker schedules `list_models()` with backoff (30 s, 1, 2, 5 min, then every 5 min) and reports the result. `AccountService.check_llm_status` (*Check again*) runs the same check at once. A successful check never overrides `quota_exceeded` (listing models works without credit), except through *Check again* or a newly saved key.
- Errors: `LLMError` → `LLMNoKey`, `LLMKeyInvalid`, `LLMQuotaExceeded`, `LLMRateLimited`, `LLMUnreachable`, `LLMTimeout`, `LLMBadOutput`. Each carries the learner message from [architecture.md](architecture.md) §5 (LLM status).

### 6.3 Database access

```mermaid
classDiagram
    class Database {
        +engine
        +session() AsyncSession
        +write_session() AsyncSession  "BEGIN IMMEDIATE"
    }
    class UnitOfWork {
        +topics: TopicRepository
        +videos: VideoRepository
        +tests: TestRepository
        +chat: ChatRepository
        +jobs: JobRepository
        +publish(event)
        +commit()  "commit, then send events"
    }
    class TopicRepository {
        +get(user_id, id) Topic
        +list_summaries(user_id, query) list~TopicSummary~
        +newest_by_match_key(user_id, key) Topic
        +prerequisites(user_id, topic_id) list~PrerequisiteRow~
        +incoming_links(user_id, topic_id) list~TopicRef~
        +recent_titles(user_id, limit) list~str~
        +lineage(user_id, topic_id) list~TopicSummary~
    }
    class EventBus {
        +publish(event)
        +subscribe() AsyncIterator~Event~
    }
    UnitOfWork --> Database
    UnitOfWork *-- TopicRepository
    UnitOfWork --> EventBus : after commit
```

- **`UnitOfWork` sends the SSE events only after the commit succeeds.** If the event went first, the client could refetch before the data is visible and show the old state; if the commit failed, the client would be told about a change that never happened.
- **Every repository read of learner data takes `user_id` as its first argument** (B10). There is deliberately no unscoped `get(id)` for learner data; the only unscoped reads are the ones jobs need for a resource whose ownership was checked when the job was started (`get_for_job(id)`), and they are named so. A missing filter then shows up in review as a missing argument, not as a silent leak.
- **Repositories are thin:** query methods only, no generic CRUD base class. The `AsyncSession` already is a unit of work; repositories exist to keep the queries (views, `match_key` lookups, the "earlier stems" query) in one tested place and out of services.
- `EventBus`: one bounded `asyncio.Queue` per SSE subscriber. A subscriber whose queue is full is disconnected (the browser reconnects and refetches) instead of slowing the publisher.
- **Events carry a `user_id`** (internal, not sent to the browser), and each SSE subscriber gets only its own user's events, `llm.status` included (each learner has their own key and status). Without the filter, one learner's browser would learn the IDs of another learner's topics.

### 6.4 Jobs

```mermaid
classDiagram
    class JobRunner {
        -tasks: dict~job_id, Task~
        -limits: dict~JobKind, Semaphore~
        +submit(job_id, kind, work: Callable~JobContext~)
        +cancel(job_id) "cancel and wait"
        +recover_on_startup()
    }
    class JobContext {
        +job_id
        +stage(name, schema, produce) T
        +saved(name, schema) T | None
    }
    JobRunner ..> JobContext : creates
    TopicService --> JobRunner : submit / cancel
    ExplanationPipeline --> JobContext : stage(...)
```

- **`JobRunner`** owns the asyncio tasks. `submit` sets the job `running`, runs `work(ctx)` under the kind's semaphore, and on an exception writes `failed` with the error. It never interprets the result: the service's `work` function does that.
- **`JobContext.stage(name, schema, produce)`**: if the job already has a saved output for `name`, return it (this is how *Retry* resumes, US-24, US-38); otherwise run `produce()`, validate, save it to `stage_outputs` in its own short transaction (B6), set `jobs.stage`, and return it. Pipelines call it like a function, without knowing about the database.
- **`cancel(job_id)`** cancels the task and **awaits it**, so the caller (delete topic, cancel video) deletes rows only after the task has stopped writing. Cancelling drops the in-flight HTTP request, which stops the provider call and the sandbox work ([architecture.md](architecture.md) §5).
- **`recover_on_startup()`**: `running` → `failed` ("interrupted"), and the resource status follows (e.g. the topic → `failed`). `queued` jobs never started, so they are submitted again.

### 6.5 Pipelines

Each pipeline is a class with its dependencies in the constructor and one `run` method that takes plain inputs and a `JobContext`, and returns a result object. It doesn't load or save domain rows (B7).

| Pipeline | Main collaborators | `run` returns |
|---|---|---|
| `TopicValidator` (stage 0, no job; called inside `TopicService.create`) | `StepLLM` for `explanation.validate` | `ValidationResult` |
| `ExplanationPipeline` | `ExplanationWriter`, `ExplanationChecker`, `ConceptExtractor` | `ExplanationResult(markdown, prerequisites)` |
| `TestGenerationPipeline` | `TestGenerator`, `QuestionVerifier`, `DuplicateDetector`, `question_types` registry | `list[FinalQuestion]` |
| `TestEvaluationPipeline` | `question_types` registry, `Judge` | `list[Grade]`, score |
| `VideoPipeline` | `VideoPlanner`, `SceneDescriber`, `StateTracker`, `StoryboardChecker`, `SceneCoder`, `CodeChecker`, `SceneRenderer`, `SandboxClient` | `VideoResult(paths, duration)` |
| `ChatAnswerPipeline` | `ChatHistoryBuilder`, `ChatAnswerer`, `ConceptExtractor` (Q&A variant) | `ChatResult(answer, concepts)` |

```mermaid
classDiagram
    class ConceptExtractor {
        +extract(text, title, existing_titles, exclude_keys, variant) list~Concept~
    }
    class ExplanationPipeline {
        +run(TopicInput, ctx) ExplanationResult
    }
    class ChatAnswerPipeline {
        +run(ChatInput, ctx) ChatResult
    }
    class QuestionTypeHandler {
        <<protocol>>
        +verify(draft, explanation) Verdict
        +grade(question, answer) Grade
        +correct_answer_text(question) str
    }
    class MultipleChoiceHandler
    class NumericalHandler
    class TheoreticalHandler
    ExplanationPipeline --> ConceptExtractor
    ChatAnswerPipeline --> ConceptExtractor
    QuestionTypeHandler <|.. MultipleChoiceHandler
    QuestionTypeHandler <|.. NumericalHandler
    QuestionTypeHandler <|.. TheoreticalHandler
    NumericalHandler --> SandboxClient
    MultipleChoiceHandler --> StepLLM : "test.mc_solver"
    TheoreticalHandler --> StepLLM : "test.theory_check / test.judge"
```

- **`ConceptExtractor` is one class used by two pipelines** ([explanation-pipeline.md](explanation-pipeline.md) §5). The `variant` selects the system prompt (lesson vs. chat answer); the call, schema and post-processing (dedupe by `match_key`, drop the own title and `exclude_keys`, cap at 10) are shared.
- **`QuestionTypeHandler` (strategy):** verification, grading and the "correct answer" text for the result page and the US-31 message all branch on the question type. One handler per type keeps each type's rules together instead of three `if type == ...` chains in three files. `TestService` uses `correct_answer_text` for the Explain message.
- **Pipelines get their `StepLLM` objects from the service**, already bound to the learner and the model (e.g. `ExplanationPipeline(writer_llm=factory.for_step(user, "explanation.write", topic.model), extractor_llm=factory.for_step(user, "explanation.extract"), ...)`). A pipeline never decides which model a step uses.
- **Video:** `StateTracker` is pure code (applies `add/change/remove` to compute start and end states). `SceneRenderer` runs the render-and-fix loop for one scene. The video pipeline saves per scene through a `SceneStore` callback that the service provides (the parallel-write reason in §3.3); this is the one place a pipeline gets a write callback beyond `JobContext`.
- **Prompts:** `PromptLibrary.render(pipeline, name, **data) -> Prompt` loads `prompts/<pipeline>/<name>.system.md` and `.user.md`, wraps data in tags with closing tags escaped, and returns the `Prompt` plus the pipeline's `prompt_version` from `manifest.toml`. The manifest also stores a hash of each template, and a unit test fails if a template changed without a version bump ([explanation-pipeline.md](explanation-pipeline.md) §9: "Changing any prompt bumps `prompt_version`").

### 6.6 Services

Services are the only code that changes status fields, starts jobs and publishes events ([architecture.md](architecture.md) §5). Each status change is checked against `domain/transitions.py`; an illegal one raises `InvalidState` (→ HTTP 409).

All service methods that act for a learner take the `User` (from the `current_user` dependency) as their first argument.

| Service | Methods (→ user story) | Uses |
|---|---|---|
| `AuthService` | `check_invite(code)`, `register(invite_code, username, password)` (US-40), `login` (US-01), `logout` (US-41), `user_for_token(token)` (every request), `create_invite`, `revoke_invite`, `reset_password` (CLI) | `UserRepository`, `InviteRepository`, `PasswordHasher` (argon2), `LoginThrottle` |
| `AccountService` | `save_api_key(provider, key)` (US-43), `delete_api_key` (US-44), `check_llm_status` (*Check again*, US-39), `get/update_settings` (US-46), `delete_account(password)` (US-45) | `LLMFactory.for_key`, `KeyVault`, `JobRunner`, `MediaStore` |
| `ModelService` | `available_models(user)` (dropdowns, US-46) | `ModelCatalog`, `LLMFactory.for_key` (cached per learner for 10 min) |
| `TopicService` | `create(config, from_prerequisite_id?, from_chat_concept_id?, video?)` (US-09–12, 14, 36, 11; runs stage 0 first), `rename` (US-05), `delete_impact(id)` (US-06 warning), `delete` (US-06, US-42), `retry` (US-38), `unlock` (US-16), `mark_prerequisite_known` (US-15), `open_prerequisite(pid)` (US-14 matching), `list/search` (US-02, 04), `breadcrumb` (US-17) | `TopicValidator`, `ExplanationPipeline`, `JobRunner`, `VideoService`, `MediaStore` |
| `VideoService` | `request(topic_id, prompt)` (US-19; one active video per learner, §3.3), `start_queued(topic_id)` (creates the job), `cancel` (US-21), `retry` (US-24), `list` (US-22) | `VideoPipeline`, `JobRunner`, `MediaStore` |
| `TestService` | `create(config)` (US-26), `open(test_id)` (US-27; sets `in_progress`, below), `save_answers` (US-28), `heartbeat`, `leave` (US-28/29), `evaluate` (US-28/29), `result` (US-30), `retry_generation`, `retry_evaluation`, `explain_message(question_id)` (US-31) | `TestGenerationPipeline`, `TestEvaluationPipeline`, `JobRunner` |
| `ExamWatcher` | background loop: evaluates abandoned exams (below) | `TestService` |
| `ChatService` | `get(topic_id)`, `ask(topic_id, text)` (US-32), `continue_(message_id)` (US-35/36), `retry(message_id)` (a `failed` question), `explain_question(question_id)` (US-31; starts the session if there is none; `409` while the session's last learner message is `pending` or `waiting`), `close(topic_id)` (US-34; cancels a running `chat_answer` job and awaits it before deleting, like topic delete) | `ChatAnswerPipeline`, `TestService.explain_message`, `JobRunner` |
| `SuggestionService` | `suggest()` (US-08) | `StepLLM` for `topics.suggest`, recent titles |
| `MediaStore` | `video_dir(id)`, `write_file(video_id, name, bytes)`, `delete_video_dir(id)`, `sweep_orphans()` | media volume |
| `Maintenance` | daily: SQLite backup (`VACUUM INTO`, keep 7), delete expired sessions and old invites | `Database` |

**Model choice in the create methods:** `TopicService.create`, `VideoService.request`, `TestService.create` and `ChatService.ask` take the `model` from the config panel. The service checks it against `ModelService.available_models(user)` (a model the learner's key can't use is a 422), stores it on the resource (B12) and in `user_settings.last_models`.

**Video, tests and Q&A need a shown explanation.** `VideoService.request` and `retry`, `TestService.create`, and `ChatService.ask`, `retry` and `explain_question` raise `InvalidState` (409, "Read the explanation first.") unless `topics.explanation_unlocked` is true. All of them build on the explanation, and the learner should read it before watching, testing or asking about it (US-19, US-25, US-32). The check is in the services, not only in the frontend, so no client can skip it. The only way to ask for a video earlier is at setup (US-11), which creates a `queued` video.

Flows that touch several objects:

- **Create a topic** (US-09–12): first stage 0 (`TopicValidator`), outside any transaction (B6). `vague` / `not_math` raises `NeedsClarification(question, suggestions)` (→ 422, kind `needs_clarification`) and nothing is stored; an LLM error propagates (→ 503) and nothing is stored either (US-38). With `ok`, the normalized title is used in one write transaction: insert `topics` (`generating`) and its `explanation` job; if `from_prerequisite_id`, set that prerequisite's `linked_topic_id` and the new topic's `created_from_topic_id`, then run the auto-unlock check on the parent; if `from_chat_concept_id`, set `started_topic_id`; if a video was requested (US-11), check the one-video-per-learner rule (§3.3) and insert a `queued` video (no job yet, §3.7). Commit, publish `topic.updated`, submit the job.
- **Explanation job finishes:** in one transaction (as [explanation-pipeline.md](explanation-pipeline.md) §7 requires), write `explanation_md`, the prerequisite rows and `status = ready`. If there are no prerequisites, unlock it (below) in the same transaction. **If the explanation fails, the queued video fails too** ("The explanation failed. Retry the video once the explanation is shown."), otherwise its loading sign would spin with nothing running.
- **Unlock** (`TopicService._unlock`, the only code that sets `explanation_unlocked`): set it to true; after the commit, publish `topic.updated` and call `VideoService.start_queued(topic_id)`, which starts the `queued` video if there is one (US-11). It has three callers, so the video start is written once:
  1. the explanation job finishes with no prerequisites;
  2. **auto-unlock** (`_maybe_unlock`), after linking or marking a prerequisite: if no row in `v_prerequisite` for the topic is `open` (assumption 2 in [user_stories.md](user_stories.md));
  3. `unlock` ("I have learnt everything…", US-16).
  Unlocking an already unlocked topic does nothing, so a double click can't start anything twice.
- **Delete a topic (US-06, US-42):**
  1. Before the dialog: `delete_impact(id)` returns the topics that link to it (`v_topic_incoming_link`), so the confirmation can warn and name them.
  2. On confirm: `JobRunner.cancel` for every active job of the topic (and await).
  3. One transaction: set `link_deleted_at = now` on every prerequisite whose `linked_topic_id` is this topic, then delete the topic row. The cascade removes its children; the FKs set `linked_topic_id`, `created_from_topic_id` and `started_topic_id` in other rows to null.
  4. After the commit: delete the video folders, publish `topic.deleted` for the topic and `topic.updated` for each topic that linked to it, so open pages show the deleted-link note at once.
- **Opening a test (US-27):** `TestService.open(test_id)` is the only way to get the questions (`POST /api/tests/{id}/open`, a `POST` because it changes state). `not_started` → `in_progress` in **both** modes, then it returns `TestForTaking`. A practice test that is already `in_progress` just returns the questions (*Continue*). An exam that is already `in_progress` was left, so it is refused (below). Setting `in_progress` at opening, not at the first answer, matters for exams: otherwise a learner could open an exam, read every question, close the tab and get it back as *Start*.
- **Closing the page during a test (US-28, US-29).** A browser that is closing can't be relied on to send a request, so there are two signals, and the backend decides in both cases:
  1. **`leave` (fast path):** on `pagehide` the frontend sends `navigator.sendBeacon('/api/tests/{id}/leave', answers)`. `sendBeacon` is built to deliver during page unload; a normal `fetch` is often cancelled. The backend saves the answers; then a **practice** test just stays `in_progress` (*Continue*), and an **exam** is evaluated.
  2. **Heartbeat (fallback):** while a test page is open, it sends `POST /heartbeat` every 15 s, which sets `tests.last_heartbeat_at`. `ExamWatcher` checks every 15 s and evaluates every exam that is `in_progress` with no heartbeat for 60 s. This covers a lost beacon, a crashed browser and a computer going to sleep. Practice tests need no fallback: their answers are saved anyway.
  - **The answers are saved while the learner works** (debounced `PUT /answers` after each change), so evaluating later gives the same result as evaluating at the moment of closing; nothing typed after the last save can be lost except the last second, which the beacon carries.
  - **Reopening an exam** that is still `in_progress` (the learner came back within the 60 s): `open` refuses with 409 and starts the evaluation, because leaving the page ended the exam (US-29). The 60 s timeout is only for when nobody comes back.
  - On backend startup, `ExamWatcher` makes one pass immediately: exams left `in_progress` while the backend was down are evaluated.
- **Register with an invite (US-40):** `check_invite` on page load (so an invalid link shows the message before the learner fills the form); then one `BEGIN IMMEDIATE` transaction: check the invite again, create the user and their `user_settings` row, mark the invite used, create a session. The learner starts with `no_key` status and is sent to the API-key setup (US-43).
- **Save an API key (US-43):** verify with `for_key(provider, key).list_models()` → encrypt → upsert `user_api_keys` → status `connected`. A failed verification returns the reason (invalid key, provider unreachable) and changes nothing.
- **Chat question:** insert the `question` (`pending`) and a `chat_answer` job. The job: build the history (only `visible` answers and their questions; concept checks are never sent back, [architecture.md](architecture.md) §5), generate the answer, extract concepts excluding `v_chat_skipped_concept`, the match keys of the learner's existing topics (a topic they generated is one they have a lesson for) and this topic's prerequisites marked *known* (the learner said they know them; decided 2026-12-05). No concepts → answer `visible`, question `answered`. Otherwise → answer `held`, a `concept_check` message with its `chat_concepts`, question `waiting`. `continue_` flips `held` → `visible` and `waiting` → `answered`.
- **Retry a failed question:** only the session's **last** learner message, and only if it is `failed` (otherwise 409). It goes back to `pending`, its `chat_answer` job row is re-queued (`attempt + 1`, one row per message, §3.7) and runs with the model stored on the message (B12). Reusing the row keeps the history free of the same question twice. Only the last message, because a later answer was built on a history that didn't contain this one.

### 6.7 API layer

- Routers are thin: parse the request, call one service method, map the result to a response schema.
- Dependencies come from `AppContainer` (built in the lifespan, stored on `app.state`) through `api/deps.py`. **No DI framework:** the object graph has about 30 objects and is built in one readable function.
- **Authentication is a router-level dependency:** every router except `auth` and `health` is mounted with `dependencies=[Depends(current_user)]`, and the handlers that need the user take it as a parameter. Being the default for the whole router means a new endpoint can't be forgotten. `current_user` reads the cookie, hashes the token, loads the session and user (`AuthService.user_for_token`), and raises `NotAuthenticated` (401) otherwise. The SSE endpoint and `/media` use the same dependency.
- Cookie flags: §3.0.
- One exception handler maps `DomainError` (404/409/422; `NeedsClarification` → 422 with `question` and `suggestions` next to `kind` and `message`) and `LLMError` (503 with the hint; `LLMNoKey` 409) to `{"error": {"kind", "message"}}`.
- **Request size limits:** answers, prompts and chat messages have maximum lengths in their schemas (e.g. 4 000 characters for a prompt). Every one of them ends up in a paid LLM call on the learner's key, and an unbounded field would let a bug spend it.
- **`TopicDetail`** (`GET /api/topics/{id}`) is assembled by the router from one service call: `v_topic_summary` (status, `explanation_unlocked`, busy flags), `explanation_md` only when unlocked, `v_prerequisite` rows, `v_topic_lineage` joined to titles (`lineage`), and the failed job's learner message (`error`). Video and test schemas carry `error` the same way. The error text stays on the job (B1); the schema only reads it.
- Response schemas for tests come in two families: `TestForTaking` (built from `v_test_question_public`) and `TestResult` (only for `evaluated` tests). The API test from [architecture.md](architecture.md) §5 asserts that no key field name appears in any response of a non-evaluated test.

## 7. Startup and shutdown (lifespan)

1. Load `Settings`. `APP_ENV` is `production` (the default) or `development` (set only by `compose.dev.yaml`); it is the one setting that says which environment the backend runs in. **Refuse to start** with `APP_ENV=production` if `APP_ENCRYPTION_KEY` is missing, `LLM_LOG_PAYLOADS=true`, or `ENABLE_DEV_SHIM=true`. Create the media folders.
2. Load the model catalog; check every structured-output schema against the strict-mode subset (§6.2).
3. `alembic upgrade head` (B9), then open `Database` with the pragmas.
4. Build `AppContainer`.
5. `JobRunner.recover_on_startup()`; `MediaStore.sweep_orphans()`.
6. Start `ExamWatcher` (one pass now, then every 15 s) and `Maintenance` (daily).
7. On shutdown: stop the background loops, cancel running jobs (they are recovered as "interrupted" next time), close the HTTP clients and the engine.

## 8. Testing the backend

| Level | What | How |
|---|---|---|
| Domain | `match_key`, test mix rotation, numeric parsing, transitions | Plain unit tests. |
| Database | Migrations, `CHECK`s, cascades, partial unique indexes, every view | A temporary SQLite **file** migrated with Alembic (not `create_all`, so views and migrations are tested too). |
| Pipelines | Stage order, check-driven retries, resume from a saved stage | `FakeLLM` (scripted responses per step name) and `FakeSandbox`; a `JobContext` backed by a dict. |
| Services | State transitions, cancel and delete ordering, events after commit | Real database + fake pipelines. |
| API | Contracts, error format, **answer secrecy** | `httpx.AsyncClient` against the app with fakes. |
| Isolation | **Every** learner-data endpoint returns 404 for another user's object, and 401 without a session; SSE sends no event of another user | One test generated from the OpenAPI route list with two users, so a new endpoint is covered without writing a new test. |
| Tests closing | `open` sets `in_progress` in both modes; `leave` for practice and exam; exam evaluated after a missing heartbeat; reopening an abandoned exam | Fake clock for `ExamWatcher`. |
| Video limit | One active video per learner: two parallel requests on different topics, a US-11 setup request, *Retry* while another video is active | Real database, concurrent requests. |
| LLM status | Automatic re-check after `rate_limited`; *Check again*; a check doesn't clear `quota_exceeded` | Fake clock, fake provider. |
| Prompts | Version bump on template change | Hash check against `manifest.toml`. |
| Accounts | Invite used once (also under a race), expired invite, throttling, account deletion removes everything | Real database, fake clock. |
| Secrets | No API key, password, token or invite code appears in any response, log line or `llm_calls` row | Search the captured logs and responses of the API tests for the test secrets. |
| Provider | Error mapping (`401`, `429` quota vs. rate limit, `5xx`, timeout), settings per catalog entry | `OpenAICompatProvider` against a local fake HTTP server (an `httpx2.MockTransport` as its client: the `openai` SDK uses `httpx2`, which `respx` does not patch). |

**No test calls a real model in CI.** Two contract tests run by hand before a release, because they cost money or need a login: the strict-schema test against OpenAI ([architecture.md](architecture.md) §12) and the shim's CLI contract test (in `llm-shim/`).

## 9. Changes this doc made in the other docs (applied 2026-12-05)

| Doc | Change | Reason |
|---|---|---|
| [explanation-pipeline.md](explanation-pipeline.md) §7 | `failed_stage`, `error` moved from the topic to `jobs`; `model` added. | B1, B12. |
| same | Prerequisite `state` is derived (`linked_topic_id`, `is_known`, `link_deleted_at` → `v_prerequisite`), with the state `link_deleted`, which counts as handled in the unlock rule. | §3.2, US-42. |
| [test-pipeline.md](test-pipeline.md) §3 | Answers in their own table `test_answers`; a closed page ends a test (practice saved, exam evaluated). | §3.4, §6.6. |
| [architecture.md](architecture.md) §5 | Conversations: no `skipped_concepts[]` column (`v_chat_skipped_concept`); held answers. Media under `videos/<video_id>/`. Pipelines use `StepLLM`, bound to learner, step and model. | B2, §3.5, §3.6, §6.2. |

## 10. Open questions

**Decided (2026-12-05):**
- **KaTeX check:** run `katex.min.js` in the backend process with an embedded JS engine (the `quickjs` package), so the image needs no second runtime. Verify on real explanations before relying on it.
- **Breadcrumb (US-17):** the frontend keeps the navigation path; `v_topic_lineage` is the fallback after a reload or when opening a topic from the sidebar.
- **Closing the browser during a test:** practice is saved and can be continued; an exam is evaluated (§6.6).
- **Hosting, keys, accounts:** hosted on a VPS; each learner brings their own API key; invite-only registration; account deletion, no data export ([architecture.md](architecture.md) §1).
- **Model selection:** the learner picks the model for the critical steps per config panel; helper steps use two defaults from the settings ([architecture.md](architecture.md) §5).
- **Fair use between learners:** one active video per learner, across all topics (US-21, §3.3). This also keeps one learner from filling the global render queue.
- **Concepts excluded from the Q&A check (US-35):** skipped concepts, topics the learner already has, and this topic's prerequisites marked *known* (§6.6).

**Open:**

1. **Should creating a topic also link matching `open` prerequisites of other topics** (same `match_key`)? Today matching happens only at click time ([explanation-pipeline.md](explanation-pipeline.md) §6). Auto-linking would make auto-unlock (US-16) happen more often. It is cheap with the `match_key` index; it is a product decision. Not in v1 unless decided.
2. **Job and log retention.** Finished `jobs` rows and `llm_calls` are kept. Prune `llm_calls` older than N days if the table grows large.
3. **Showing the learner their usage.** `llm_calls.cost_usd` per learner exists; a "cost of this video / this month" line in the settings page would help learners who pay their own bill. Not in any user story yet.

## 11. Decisions made while implementing (step 4, 2026-12-06)

Choices the sections above left open, made in the code; each has its reason. Change them here first if they turn out wrong.

| Topic | Decision | Reason |
|---|---|---|
| Job handlers | Each service registers a `JobHandler` (`run(ctx)`, `failed(job_id, kind, message)`) per `JobKind` with `JobRunner.register`; `TestService` uses two small adapters (generation, evaluation). Concurrency limits are per kind (explanation 8, video 2, test generation 4, test evaluation 4, chat 8). | `jobs/` stays kind-agnostic (§6.4), and one slow kind (video) can't hold every slot. |
| Job failures | `JobFailed`, `LLMError` and `DomainError` carry a learner message that goes to the handler; any other exception becomes a generic message, the details only in the log. | B1: the learner sees a useful sentence, never a stack trace. |
| Field checks in structured output | `StepLLM.generate_structured(prompt, schema, check)`: `check` raises `ValueError` when the fields don't fit together (e.g. stage 0 `ok` without a title); that counts as a schema error and is retried once. | The strict schema can't express "required if"; the retry rule stays in one place. |
| Test question variants | One model per question type with only its own fields (no null fields of the other types); near-duplicates are found by `normalize_stem` (the match key without `$`). | Smaller schemas for the model; test-pipeline.md §9 point 3 starts with normalized text. |
| A queued video when its explanation fails | The video becomes `failed` with a job row that holds the message (the video job is created only for this). | A failed video always has a job with the learner's message (§6.7 `error`), so the UI needs no special case. |
| Prompts not in the docs | `chat/answer`, `chat/question`, `chat/extract`, `topics/suggest` and the condensed `video/manim_guide.md` were written during implementation, in the conventions of explanation-pipeline.md §9. Each pipeline has `manifest.toml` (version + hashes). | The docs specify these steps but give no prompt text. |
| Q&A history | The lesson goes into the first user message (data), the rules into the system message. | The system message stays the same across questions (cacheable); data stays in user messages (explanation-pipeline.md §9). |
| Q&A in flight | `ask` and `explain_question` answer 409 while the last learner message is `pending` **or `waiting`**. A *Retry* re-queues the message's one job row (§3.7). | A question asked while a concept check waits would leave the check unanswered; one row per message is what `ux_job_chat` enforces. |
| Concept check row | `concept_check` messages have empty `content`; the concepts are the `chat_concepts` rows. | The buttons are the content; nothing else is shown. |
| Suggestions | On an LLM error the starter topics are returned instead of an error; the cache holds at most 1000 learners. | US-08 is optional help; the new-topic page must not break because of it. The status indicator still shows the LLM problem. |
| Sessions | The cookie lives 400 days (browser maximum); the real expiry is the server-side sliding 30 days (§3.0). A password reset ends all of the account's sessions. | A fixed cookie expiry would log out an active learner after 30 days; a reset is usually because a password leaked. |
| Client IP for throttling | The first `X-Forwarded-For` value, else the socket address. | Caddy sets the header to the real client (it doesn't trust an incoming one); in production only Caddy reaches the backend. |
| `leave` (beacon) | The body is parsed whatever its content type (≤ 64 KB); an empty body saves nothing. | `sendBeacon` may send `text/plain`. |
| `GET /api/health` | `{"status": "ok", "sandbox": true/false}`; no session. | architecture.md §6 asks whether the sandbox is reachable; it reveals nothing about learners. |
| Media files | `GET /media/videos/{id}/{video.mp4\|subtitles.srt}` through `FileResponse` (Range support), after the ownership check. | Not a static folder: B10. |
| Sandbox client timeouts | Each endpoint's timeout = the sandbox's own limit + its queue wait + a margin. | A request first waits for a sandbox slot (sandbox.md X8); a shorter timeout would fail healthy renders. |
| Startup | Expired sessions and old invites are also deleted at startup; the first backup runs 60 s after startup, then daily. `ExamWatcher` makes one pass before the API serves. | §3.0 says "at startup and once a day"; the delay keeps a dev `--reload` loop from writing a backup per restart. |
| Development without `APP_ENCRYPTION_KEY` | A temporary key is used (with a warning); keys saved with it can't be read after a restart, and the learner re-enters the key (`KeyUnreadable`). | Production refuses to start without it (§7); dev should start from a fresh clone. |
| Explanation before it is unlocked | `TopicDetail.explanation_md` is null until `explanation_unlocked`. | US-13: the learner sees the prerequisites first; the client can't show what it doesn't get. |
| KaTeX | The backend checks formulas with KaTeX **0.19.1** (vendored, run in `quickjs`); the frontend pins the same version (frontend.md `MathMarkdown`). KaTeX's error message goes into the rewrite prompt without the combining underlines (U+0332) it puts under the failing part. | A formula that passes the check must render the same in the browser. The underlines make the LaTeX in the message unreadable (`\̲n̲r̲o̲m̲`); "at position N" already says where. |
| Response enums | Every status, kind, mode, difficulty and question type in a response is typed with its `domain/enums.py` enum (`TopicStatus`, `VideoStatus`, `TestStatus`, `ChatKind`, `LLMStatus`, `PrerequisiteState`, …), not `str`. The builders convert the stored text (`TopicStatus(s.status)`), so an invalid stored value fails loudly. Added in step 5 (2026-12-06). | The OpenAPI schema then lists the values, and the frontend's generated types are unions: a status the UI doesn't handle is a type error, and no hand-written copy of the values can drift. |
| Providers in the settings | `GET/PATCH /api/me/settings` include `providers: [{id, label}]`, the enabled providers of `config/models.toml` (each has a `label`). Added in step 5 (2026-12-06). | The key form (US-43) must offer the providers the backend accepts; the dev shim exists only with `ENABLE_DEV_SHIM`, which only the backend knows. A list in the client would be a copy of backend configuration. |
| Logging (`app/logs.py`) | The `app.*` loggers print at INFO to stderr, with metadata only: job start / success / failure (id, kind, duration, error **kind**), one line per LLM call (step, provider/model, outcome, ms, tokens, job, user id), restart recovery, backups. Outside development a traceback keeps its frames and exception types but not the exception messages. uvicorn's access log has the invite code replaced by `***`. | Without it only warnings reached the console (uvicorn configures only its own loggers), so a failed job was invisible. Learner content is never logged (architecture.md §5), and an exception message can quote it (a Pydantic error shows the rejected LLM output); development has no real learner data and needs the messages. |
| Cut-off answers | `finish_reason: "length"` is `LLMBadOutput`; that call's token usage is not logged. | Accepted: a rare case, and the call failed anyway. |
| Panel names | `last_models` keys are `explanation`, `video`, `test`, `chat` (§3.0); frontend.md and the catalog comment use the same names. | One name per panel across the API. |
| Tests | `AppContainer.build(settings, db=, factory=, sandbox=)` lets the tests put `FakeFactory` / `FakeSandbox` in; nothing else is replaced. | §8: no test calls a real model or the real sandbox, and the rest of the object graph is the real one. |
