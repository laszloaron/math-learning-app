"""Initial schema: every table, index and CHECK of docs/backend.md §3, and the views of §4.

The view SQL is written out here (not imported), so this migration keeps creating the views it
was written for; a later change to a view is a new migration that drops and recreates it.

Revision ID: 0001
Revises:
Create Date: 2026-12-05 23:36:01.090312
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


VIEWS = {
    "v_topic_summary": """CREATE VIEW v_topic_summary AS
SELECT t.id, t.user_id, t.title, t.match_key, t.status, t.explanation_unlocked, t.created_at,
       t.status = 'generating' AS explanation_busy,
       EXISTS (SELECT 1 FROM videos v WHERE v.topic_id = t.id
               AND v.status IN ('queued','generating')) AS video_active,
       EXISTS (SELECT 1 FROM videos v WHERE v.topic_id = t.id
               AND (v.status = 'generating'
                    OR (v.status = 'queued' AND t.status = 'generating'))) AS video_busy,
       EXISTS (SELECT 1 FROM tests s WHERE s.topic_id = t.id
               AND s.status IN ('generating','evaluating')) AS test_busy
FROM topics t""",
    "v_prerequisite": """CREATE VIEW v_prerequisite AS
SELECT p.id, p.topic_id, p.position, p.title, p.match_key, p.reason,
       CASE WHEN p.linked_topic_id IS NOT NULL THEN 'linked'
            WHEN p.link_deleted_at IS NOT NULL THEN 'link_deleted'
            WHEN p.is_known THEN 'known'
            ELSE 'open' END AS state,
       p.linked_topic_id,
       lt.title AS linked_topic_title
FROM prerequisites p
LEFT JOIN topics lt ON lt.id = p.linked_topic_id""",
    "v_topic_lineage": """CREATE VIEW v_topic_lineage AS
WITH RECURSIVE chain(topic_id, ancestor_id, depth) AS (
    SELECT id, created_from_topic_id, 1 FROM topics WHERE created_from_topic_id IS NOT NULL
    UNION ALL
    SELECT c.topic_id, t.created_from_topic_id, c.depth + 1
    FROM chain c JOIN topics t ON t.id = c.ancestor_id
    WHERE t.created_from_topic_id IS NOT NULL AND c.depth < 20
)
SELECT topic_id, ancestor_id, depth FROM chain""",
    "v_test_summary": """CREATE VIEW v_test_summary AS
SELECT s.id, s.topic_id, s.mode, s.difficulty, s.status, s.score, s.created_at,
       (SELECT COUNT(*) FROM test_answers a JOIN test_questions q ON q.id = a.question_id
        WHERE q.test_id = s.id) AS answered_count
FROM tests s""",
    "v_test_question_public": """CREATE VIEW v_test_question_public AS
SELECT id, test_id, position, type, stem, options FROM test_questions""",
    "v_chat_skipped_concept": """CREATE VIEW v_chat_skipped_concept AS
SELECT DISTINCT q.session_id, c.match_key
FROM chat_concepts c
JOIN chat_messages cc ON cc.id = c.message_id
JOIN chat_messages q  ON q.id = cc.reply_to_id
WHERE q.status = 'answered'""",
    "v_topic_incoming_link": """CREATE VIEW v_topic_incoming_link AS
SELECT p.linked_topic_id AS topic_id, t.id AS from_topic_id, t.title AS from_topic_title
FROM prerequisites p JOIN topics t ON t.id = p.topic_id
WHERE p.linked_topic_id IS NOT NULL""",
    "v_llm_usage": """CREATE VIEW v_llm_usage AS
SELECT step, model, prompt_version,
       COUNT(*) AS calls,
       SUM(outcome <> 'ok') AS failures,
       SUM(input_tokens) AS input_tokens, SUM(output_tokens) AS output_tokens,
       SUM(cost_usd) AS cost_usd,
       AVG(latency_ms) AS avg_latency_ms
FROM llm_calls GROUP BY step, model, prompt_version""",
}


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("username", sa.Text(), nullable=False),
        sa.Column("username_key", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("last_login_at", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("username_key", name=op.f("uq_users_username_key")),
        sqlite_autoincrement=True,
    )
    op.create_table(
        "auth_sessions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.Text(), nullable=False),
        sa.Column("last_seen_at", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_auth_sessions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_auth_sessions")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_auth_sessions_token_hash")),
        sqlite_autoincrement=True,
    )
    with op.batch_alter_table("auth_sessions", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_auth_sessions_user_id"), ["user_id"], unique=False)

    op.create_table(
        "invites",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code_hash", sa.Text(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.Text(), nullable=False),
        sa.Column("used_by_user_id", sa.Integer(), nullable=True),
        sa.Column("used_at", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["used_by_user_id"],
            ["users.id"],
            name=op.f("fk_invites_used_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_invites")),
        sa.UniqueConstraint("code_hash", name=op.f("uq_invites_code_hash")),
        sqlite_autoincrement=True,
    )
    op.create_table(
        "topics",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("match_key", sa.Text(), nullable=False),
        sa.Column(
            "detail_level",
            sa.Enum(
                "refresh",
                "from_the_beginning",
                name="detail_level",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("user_prompt", sa.Text(), nullable=True),
        sa.Column("explanation_md", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "generating",
                "ready",
                "failed",
                name="topic_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("explanation_unlocked", sa.Boolean(), nullable=False),
        sa.Column("created_from_topic_id", sa.Integer(), nullable=True),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("prompt_version", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_from_topic_id"],
            ["topics.id"],
            name=op.f("fk_topics_created_from_topic_id_topics"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_topics_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_topics")),
        sqlite_autoincrement=True,
    )
    with op.batch_alter_table("topics", schema=None) as batch_op:
        batch_op.create_index("ix_topics_user_created", ["user_id", "created_at"], unique=False)
        batch_op.create_index("ix_topics_user_match_key", ["user_id", "match_key"], unique=False)

    op.create_table(
        "user_api_keys",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("key_encrypted", sa.LargeBinary(), nullable=False),
        sa.Column("key_last4", sa.Text(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "valid",
                "invalid",
                "quota_exceeded",
                name="key_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("verified_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_api_keys_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_user_api_keys")),
    )
    op.create_table(
        "user_settings",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("small_tasks_model", sa.Text(), nullable=True),
        sa.Column("checking_model", sa.Text(), nullable=True),
        sa.Column("last_models", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "json_valid(last_models)", name=op.f("ck_user_settings_last_models_json")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_settings_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_user_settings")),
    )
    op.create_table(
        "chat_sessions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("topic_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["topic_id"],
            ["topics.id"],
            name=op.f("fk_chat_sessions_topic_id_topics"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chat_sessions")),
        sa.UniqueConstraint("topic_id", name=op.f("uq_chat_sessions_topic_id")),
        sqlite_autoincrement=True,
    )
    op.create_table(
        "prerequisites",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("topic_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("match_key", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("linked_topic_id", sa.Integer(), nullable=True),
        sa.Column("is_known", sa.Boolean(), nullable=False),
        sa.Column("link_deleted_at", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["linked_topic_id"],
            ["topics.id"],
            name=op.f("fk_prerequisites_linked_topic_id_topics"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["topic_id"],
            ["topics.id"],
            name=op.f("fk_prerequisites_topic_id_topics"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_prerequisites")),
        sa.UniqueConstraint(
            "topic_id", "match_key", name=op.f("uq_prerequisites_topic_id_match_key")
        ),
        sa.UniqueConstraint(
            "topic_id", "position", name=op.f("uq_prerequisites_topic_id_position")
        ),
        sqlite_autoincrement=True,
    )
    with op.batch_alter_table("prerequisites", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_prerequisites_linked_topic_id"), ["linked_topic_id"], unique=False
        )

    op.create_table(
        "tests",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("topic_id", sa.Integer(), nullable=False),
        sa.Column(
            "mode",
            sa.Enum(
                "practice",
                "exam",
                name="test_mode",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "difficulty",
            sa.Enum(
                "easy",
                "medium",
                "hard",
                name="difficulty",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("question_types", sa.Text(), nullable=False),
        sa.Column("user_prompt", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "generating",
                "not_started",
                "in_progress",
                "evaluating",
                "evaluated",
                "generation_failed",
                "evaluation_failed",
                name="test_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("score", sa.Integer(), nullable=True),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("prompt_version", sa.Text(), nullable=True),
        sa.Column("last_heartbeat_at", sa.Text(), nullable=True),
        sa.Column("evaluated_at", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.CheckConstraint("json_valid(question_types)", name=op.f("ck_tests_question_types_json")),
        sa.CheckConstraint("score IS NULL OR score BETWEEN 0 AND 5", name=op.f("ck_tests_score")),
        sa.ForeignKeyConstraint(
            ["topic_id"], ["topics.id"], name=op.f("fk_tests_topic_id_topics"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tests")),
        sqlite_autoincrement=True,
    )
    with op.batch_alter_table("tests", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_tests_topic_id"), ["topic_id"], unique=False)

    op.create_table(
        "videos",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("topic_id", sa.Integer(), nullable=False),
        sa.Column("user_prompt", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "queued",
                "generating",
                "ready",
                "failed",
                name="video_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("plan_json", sa.Text(), nullable=True),
        sa.Column("file_path", sa.Text(), nullable=True),
        sa.Column("srt_path", sa.Text(), nullable=True),
        sa.Column("duration_s", sa.Float(), nullable=True),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("prompt_version", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "plan_json IS NULL OR json_valid(plan_json)", name=op.f("ck_videos_plan_json")
        ),
        sa.ForeignKeyConstraint(
            ["topic_id"], ["topics.id"], name=op.f("fk_videos_topic_id_topics"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_videos")),
        sqlite_autoincrement=True,
    )
    with op.batch_alter_table("videos", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_videos_topic_id"), ["topic_id"], unique=False)
        batch_op.create_index(
            "ux_video_active",
            ["topic_id"],
            unique=True,
            sqlite_where=sa.text("status IN ('queued','generating')"),
        )

    op.create_table(
        "test_questions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("test_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column(
            "type",
            sa.Enum(
                "multiple_choice",
                "numerical",
                "theoretical",
                name="question_type",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("objective", sa.Text(), nullable=False),
        sa.Column("stem", sa.Text(), nullable=False),
        sa.Column("options", sa.Text(), nullable=True),
        sa.Column("correct_index", sa.Integer(), nullable=True),
        sa.Column("distractor_notes", sa.Text(), nullable=True),
        sa.Column("solution_code", sa.Text(), nullable=True),
        sa.Column("answer_value", sa.Float(), nullable=True),
        sa.Column("decimals", sa.Integer(), nullable=True),
        sa.Column("abs_tol", sa.Float(), nullable=True),
        sa.Column("rel_tol", sa.Float(), nullable=True),
        sa.Column("reference_answer", sa.Text(), nullable=True),
        sa.Column("rubric", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "type <> 'multiple_choice' OR (options IS NOT NULL AND json_valid(options) AND correct_index BETWEEN 0 AND 3)",
            name=op.f("ck_test_questions_mc_fields"),
        ),
        sa.CheckConstraint(
            "type <> 'numerical' OR (solution_code IS NOT NULL AND answer_value IS NOT NULL AND decimals IS NOT NULL AND abs_tol IS NOT NULL AND rel_tol IS NOT NULL)",
            name=op.f("ck_test_questions_numerical_fields"),
        ),
        sa.CheckConstraint(
            "type <> 'theoretical' OR (reference_answer IS NOT NULL AND rubric IS NOT NULL AND json_valid(rubric))",
            name=op.f("ck_test_questions_theoretical_fields"),
        ),
        sa.CheckConstraint("position BETWEEN 0 AND 4", name=op.f("ck_test_questions_position")),
        sa.ForeignKeyConstraint(
            ["test_id"],
            ["tests.id"],
            name=op.f("fk_test_questions_test_id_tests"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_test_questions")),
        sa.UniqueConstraint("test_id", "position", name=op.f("uq_test_questions_test_id_position")),
        sqlite_autoincrement=True,
    )
    op.create_table(
        "video_scenes",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("video_id", sa.Integer(), nullable=False),
        sa.Column("idx", sa.Integer(), nullable=False),
        sa.Column("start_state_json", sa.Text(), nullable=True),
        sa.Column("storyboard_json", sa.Text(), nullable=True),
        sa.Column("code", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "planned",
                "described",
                "coded",
                "rendered",
                "failed",
                name="scene_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("code_attempts", sa.Integer(), nullable=False),
        sa.Column("fix_attempts", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("final_path", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "start_state_json IS NULL OR json_valid(start_state_json)",
            name=op.f("ck_video_scenes_start_state_json"),
        ),
        sa.CheckConstraint(
            "storyboard_json IS NULL OR json_valid(storyboard_json)",
            name=op.f("ck_video_scenes_storyboard_json"),
        ),
        sa.ForeignKeyConstraint(
            ["video_id"],
            ["videos.id"],
            name=op.f("fk_video_scenes_video_id_videos"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_video_scenes")),
        sa.UniqueConstraint("video_id", "idx", name=op.f("uq_video_scenes_video_id_idx")),
        sqlite_autoincrement=True,
    )
    op.create_table(
        "chat_messages",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column(
            "role",
            sa.Enum(
                "user",
                "assistant",
                name="chat_role",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "kind",
            sa.Enum(
                "question",
                "explain_request",
                "answer",
                "concept_check",
                name="chat_kind",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "waiting",
                "answered",
                "failed",
                "held",
                "visible",
                "shown",
                name="chat_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("display_text", sa.Text(), nullable=True),
        sa.Column("reply_to_id", sa.Integer(), nullable=True),
        sa.Column("test_question_id", sa.Integer(), nullable=True),
        sa.Column("model", sa.Text(), nullable=True),
        sa.Column("prompt_version", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "(kind IN ('question','explain_request') AND role = 'user' AND status IN ('pending','waiting','answered','failed')) OR (kind = 'answer' AND role = 'assistant' AND status IN ('held','visible')) OR (kind = 'concept_check' AND role = 'assistant' AND status = 'shown')",
            name=op.f("ck_chat_messages_kind_status"),
        ),
        sa.ForeignKeyConstraint(
            ["reply_to_id"],
            ["chat_messages.id"],
            name=op.f("fk_chat_messages_reply_to_id_chat_messages"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["chat_sessions.id"],
            name=op.f("fk_chat_messages_session_id_chat_sessions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["test_question_id"],
            ["test_questions.id"],
            name=op.f("fk_chat_messages_test_question_id_test_questions"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chat_messages")),
        sqlite_autoincrement=True,
    )
    with op.batch_alter_table("chat_messages", schema=None) as batch_op:
        batch_op.create_index("ix_chat_messages_session_order", ["session_id", "id"], unique=False)

    op.create_table(
        "test_answers",
        sa.Column("question_id", sa.Integer(), nullable=False),
        sa.Column("choice_index", sa.Integer(), nullable=True),
        sa.Column("text", sa.Text(), nullable=True),
        sa.Column("is_correct", sa.Boolean(), nullable=True),
        sa.Column("judge_points", sa.Text(), nullable=True),
        sa.Column("judge_justification", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "choice_index IS NOT NULL OR text IS NOT NULL", name=op.f("ck_test_answers_answered")
        ),
        sa.CheckConstraint(
            "judge_points IS NULL OR json_valid(judge_points)",
            name=op.f("ck_test_answers_judge_points"),
        ),
        sa.ForeignKeyConstraint(
            ["question_id"],
            ["test_questions.id"],
            name=op.f("fk_test_answers_question_id_test_questions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("question_id", name=op.f("pk_test_answers")),
    )
    op.create_table(
        "chat_concepts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("message_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("match_key", sa.Text(), nullable=False),
        sa.Column("started_topic_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["chat_messages.id"],
            name=op.f("fk_chat_concepts_message_id_chat_messages"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["started_topic_id"],
            ["topics.id"],
            name=op.f("fk_chat_concepts_started_topic_id_topics"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chat_concepts")),
        sa.UniqueConstraint(
            "message_id", "position", name=op.f("uq_chat_concepts_message_id_position")
        ),
        sqlite_autoincrement=True,
    )
    op.create_table(
        "jobs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
                "explanation",
                "video",
                "test_generation",
                "test_evaluation",
                "chat_answer",
                name="job_kind",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("topic_id", sa.Integer(), nullable=False),
        sa.Column("video_id", sa.Integer(), nullable=True),
        sa.Column("test_id", sa.Integer(), nullable=True),
        sa.Column("chat_message_id", sa.Integer(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "queued",
                "running",
                "succeeded",
                "failed",
                "cancelled",
                name="job_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("stage", sa.Text(), nullable=True),
        sa.Column("stage_outputs", sa.Text(), nullable=False),
        sa.Column("error_kind", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.Text(), nullable=True),
        sa.Column("finished_at", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "(kind = 'explanation' AND video_id IS NULL AND test_id IS NULL AND chat_message_id IS NULL) OR (kind = 'video' AND video_id IS NOT NULL AND test_id IS NULL AND chat_message_id IS NULL) OR (kind IN ('test_generation','test_evaluation') AND test_id IS NOT NULL AND video_id IS NULL AND chat_message_id IS NULL) OR (kind = 'chat_answer' AND chat_message_id IS NOT NULL AND video_id IS NULL AND test_id IS NULL)",
            name=op.f("ck_jobs_target"),
        ),
        sa.CheckConstraint("json_valid(stage_outputs)", name=op.f("ck_jobs_stage_outputs_json")),
        sa.ForeignKeyConstraint(
            ["chat_message_id"],
            ["chat_messages.id"],
            name=op.f("fk_jobs_chat_message_id_chat_messages"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["test_id"], ["tests.id"], name=op.f("fk_jobs_test_id_tests"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["topic_id"], ["topics.id"], name=op.f("fk_jobs_topic_id_topics"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["video_id"], ["videos.id"], name=op.f("fk_jobs_video_id_videos"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_jobs")),
        sqlite_autoincrement=True,
    )
    with op.batch_alter_table("jobs", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_jobs_status"), ["status"], unique=False)
        batch_op.create_index(
            "ux_job_chat",
            ["chat_message_id"],
            unique=True,
            sqlite_where=sa.text("kind = 'chat_answer'"),
        )
        batch_op.create_index(
            "ux_job_explanation",
            ["topic_id"],
            unique=True,
            sqlite_where=sa.text("kind = 'explanation'"),
        )
        batch_op.create_index(
            "ux_job_test",
            ["test_id", "kind"],
            unique=True,
            sqlite_where=sa.text("test_id IS NOT NULL"),
        )
        batch_op.create_index(
            "ux_job_video", ["video_id"], unique=True, sqlite_where=sa.text("kind = 'video'")
        )

    op.create_table(
        "llm_calls",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=True),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("step", sa.Text(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("prompt_version", sa.Text(), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("cost_usd", sa.Float(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column(
            "outcome",
            sa.Enum(
                "ok",
                "schema_error",
                "timeout",
                "rate_limited",
                "quota_exceeded",
                "key_invalid",
                "unreachable",
                "error",
                name="call_outcome",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("request_json", sa.Text(), nullable=True),
        sa.Column("response_text", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["job_id"], ["jobs.id"], name=op.f("fk_llm_calls_job_id_jobs"), ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_llm_calls_user_id_users"), ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_llm_calls")),
        sqlite_autoincrement=True,
    )
    with op.batch_alter_table("llm_calls", schema=None) as batch_op:
        batch_op.create_index("ix_llm_calls_step_created", ["step", "created_at"], unique=False)

    for sql in VIEWS.values():
        op.execute(sql)


def downgrade() -> None:
    for name in reversed(VIEWS):
        op.execute(f"DROP VIEW IF EXISTS {name}")
    with op.batch_alter_table("llm_calls", schema=None) as batch_op:
        batch_op.drop_index("ix_llm_calls_step_created")

    op.drop_table("llm_calls")
    with op.batch_alter_table("jobs", schema=None) as batch_op:
        batch_op.drop_index("ux_job_video", sqlite_where=sa.text("kind = 'video'"))
        batch_op.drop_index("ux_job_test", sqlite_where=sa.text("test_id IS NOT NULL"))
        batch_op.drop_index("ux_job_explanation", sqlite_where=sa.text("kind = 'explanation'"))
        batch_op.drop_index("ux_job_chat", sqlite_where=sa.text("kind = 'chat_answer'"))
        batch_op.drop_index(batch_op.f("ix_jobs_status"))

    op.drop_table("jobs")
    op.drop_table("chat_concepts")
    op.drop_table("test_answers")
    with op.batch_alter_table("chat_messages", schema=None) as batch_op:
        batch_op.drop_index("ix_chat_messages_session_order")

    op.drop_table("chat_messages")
    op.drop_table("video_scenes")
    op.drop_table("test_questions")
    with op.batch_alter_table("videos", schema=None) as batch_op:
        batch_op.drop_index(
            "ux_video_active", sqlite_where=sa.text("status IN ('queued','generating')")
        )
        batch_op.drop_index(batch_op.f("ix_videos_topic_id"))

    op.drop_table("videos")
    with op.batch_alter_table("tests", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_tests_topic_id"))

    op.drop_table("tests")
    with op.batch_alter_table("prerequisites", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_prerequisites_linked_topic_id"))

    op.drop_table("prerequisites")
    op.drop_table("chat_sessions")
    op.drop_table("user_settings")
    op.drop_table("user_api_keys")
    with op.batch_alter_table("topics", schema=None) as batch_op:
        batch_op.drop_index("ix_topics_user_match_key")
        batch_op.drop_index("ix_topics_user_created")

    op.drop_table("topics")
    op.drop_table("invites")
    with op.batch_alter_table("auth_sessions", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_auth_sessions_user_id"))

    op.drop_table("auth_sessions")
    op.drop_table("users")
