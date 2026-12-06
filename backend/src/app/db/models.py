"""ORM tables (docs/backend.md §3).

- Enums are text with a CHECK (`native_enum=False, create_constraint=True`, §2).
- JSON columns are TEXT with `CHECK (json_valid(col))`; their shape is validated by Pydantic
  before writing.
- Time is UTC, stored as ISO-8601 text.
- Views live on a separate `ViewBase` (views.py), so `create_all` and autogenerate skip them.
"""

import json
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

import sqlalchemy as sa
from sqlalchemy import CheckConstraint, ForeignKey, Index, MetaData, UniqueConstraint
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator

from app.domain.enums import CallOutcome as CallOutcomeEnum
from app.domain.enums import (
    ChatKind,
    ChatRole,
    ChatStatus,
    DetailLevel,
    Difficulty,
    JobKind,
    JobStatus,
    KeyStatus,
    QuestionType,
    SceneStatus,
    TestMode,
    TestStatus,
    TopicStatus,
    VideoStatus,
)

NAMING = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


def utcnow() -> datetime:
    return datetime.now(UTC)


class UTCDateTime(TypeDecorator[datetime]):
    """An aware UTC datetime stored as ISO-8601 text (backend.md §2)."""

    impl = sa.Text
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> str | None:
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        return value.astimezone(UTC).isoformat(timespec="microseconds")

    def process_result_value(self, value: str | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        parsed = datetime.fromisoformat(value)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


class JSONText(TypeDecorator[Any]):
    """JSON stored as TEXT; the table adds `CHECK (json_valid(col))`."""

    impl = sa.Text
    cache_ok = True

    def process_bind_param(self, value: Any, dialect: Dialect) -> str | None:
        return None if value is None else json.dumps(value, ensure_ascii=False)

    def process_result_value(self, value: str | None, dialect: Dialect) -> Any:
        return None if value is None else json.loads(value)


def enum_column(enum: type[StrEnum], name: str) -> sa.Enum:
    return sa.Enum(
        enum,
        native_enum=False,
        create_constraint=True,
        length=32,
        name=name,
        values_callable=lambda e: [m.value for m in e],
        validate_strings=True,
    )


def json_valid(column: str, table: str) -> CheckConstraint:
    return CheckConstraint(f"json_valid({column})", name=f"{column}_json")


class Base(DeclarativeBase):
    """Base of the tables. Views use a separate `ViewBase` (backend.md §4)."""

    metadata = MetaData(naming_convention=NAMING)


class _Created:
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class _Timestamps(_Created):
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)


# --- 3.0 accounts -----------------------------------------------------------------------------


class User(_Timestamps, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(sa.Text)
    username_key: Mapped[str] = mapped_column(sa.Text, unique=True)
    password_hash: Mapped[str] = mapped_column(sa.Text)
    last_login_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    __table_args__ = {"sqlite_autoincrement": True}


class AuthSession(_Created, Base):
    __tablename__ = "auth_sessions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(sa.Text, unique=True)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    last_seen_at: Mapped[datetime] = mapped_column(UTCDateTime)

    __table_args__ = {"sqlite_autoincrement": True}


class Invite(_Created, Base):
    __tablename__ = "invites"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    code_hash: Mapped[str] = mapped_column(sa.Text, unique=True)
    note: Mapped[str | None] = mapped_column(sa.Text)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    used_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    used_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    __table_args__ = {"sqlite_autoincrement": True}


class UserApiKey(_Timestamps, Base):
    __tablename__ = "user_api_keys"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    provider: Mapped[str] = mapped_column(sa.Text)
    key_encrypted: Mapped[bytes] = mapped_column(sa.LargeBinary)
    key_last4: Mapped[str] = mapped_column(sa.Text)
    status: Mapped[KeyStatus] = mapped_column(enum_column(KeyStatus, "key_status"))
    verified_at: Mapped[datetime] = mapped_column(UTCDateTime)


class UserSettings(_Timestamps, Base):
    __tablename__ = "user_settings"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    small_tasks_model: Mapped[str | None] = mapped_column(sa.Text)
    checking_model: Mapped[str | None] = mapped_column(sa.Text)
    last_models: Mapped[dict[str, str]] = mapped_column(JSONText, default=dict)

    __table_args__ = (json_valid("last_models", "user_settings"),)


# --- 3.1 / 3.2 topics and prerequisites -------------------------------------------------------


class Topic(_Timestamps, Base):
    __tablename__ = "topics"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(sa.Text)
    match_key: Mapped[str] = mapped_column(sa.Text)
    detail_level: Mapped[DetailLevel] = mapped_column(enum_column(DetailLevel, "detail_level"))
    user_prompt: Mapped[str | None] = mapped_column(sa.Text)
    explanation_md: Mapped[str | None] = mapped_column(sa.Text)
    status: Mapped[TopicStatus] = mapped_column(enum_column(TopicStatus, "topic_status"))
    explanation_unlocked: Mapped[bool] = mapped_column(sa.Boolean, default=False)
    created_from_topic_id: Mapped[int | None] = mapped_column(
        ForeignKey("topics.id", ondelete="SET NULL")
    )
    model: Mapped[str] = mapped_column(sa.Text)
    prompt_version: Mapped[str | None] = mapped_column(sa.Text)

    __table_args__ = (
        Index("ix_topics_user_created", "user_id", "created_at"),
        Index("ix_topics_user_match_key", "user_id", "match_key"),
        {"sqlite_autoincrement": True},
    )


class Prerequisite(_Timestamps, Base):
    __tablename__ = "prerequisites"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    topic_id: Mapped[int] = mapped_column(ForeignKey("topics.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(sa.Integer)
    title: Mapped[str] = mapped_column(sa.Text)
    match_key: Mapped[str] = mapped_column(sa.Text)
    reason: Mapped[str] = mapped_column(sa.Text, default="")
    linked_topic_id: Mapped[int | None] = mapped_column(
        ForeignKey("topics.id", ondelete="SET NULL"), index=True
    )
    is_known: Mapped[bool] = mapped_column(sa.Boolean, default=False)
    link_deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    __table_args__ = (
        UniqueConstraint("topic_id", "position"),
        UniqueConstraint("topic_id", "match_key"),
        {"sqlite_autoincrement": True},
    )


# --- 3.3 videos -------------------------------------------------------------------------------


class Video(_Timestamps, Base):
    __tablename__ = "videos"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    topic_id: Mapped[int] = mapped_column(ForeignKey("topics.id", ondelete="CASCADE"), index=True)
    user_prompt: Mapped[str | None] = mapped_column(sa.Text)
    status: Mapped[VideoStatus] = mapped_column(enum_column(VideoStatus, "video_status"))
    plan_json: Mapped[Any | None] = mapped_column(JSONText)
    file_path: Mapped[str | None] = mapped_column(sa.Text)
    srt_path: Mapped[str | None] = mapped_column(sa.Text)
    duration_s: Mapped[float | None] = mapped_column(sa.Float)
    model: Mapped[str] = mapped_column(sa.Text)
    prompt_version: Mapped[str | None] = mapped_column(sa.Text)

    __table_args__ = (
        CheckConstraint("plan_json IS NULL OR json_valid(plan_json)", name="plan_json"),
        # The per-topic guard of the one-active-video rule (backend.md §3.3); the per-learner
        # rule is checked in VideoService inside BEGIN IMMEDIATE.
        Index(
            "ux_video_active",
            "topic_id",
            unique=True,
            sqlite_where=sa.text("status IN ('queued','generating')"),
        ),
        {"sqlite_autoincrement": True},
    )


class VideoScene(_Timestamps, Base):
    __tablename__ = "video_scenes"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    video_id: Mapped[int] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"))
    idx: Mapped[int] = mapped_column(sa.Integer)
    start_state_json: Mapped[Any | None] = mapped_column(JSONText)
    storyboard_json: Mapped[Any | None] = mapped_column(JSONText)
    code: Mapped[str | None] = mapped_column(sa.Text)
    status: Mapped[SceneStatus] = mapped_column(enum_column(SceneStatus, "scene_status"))
    code_attempts: Mapped[int] = mapped_column(sa.Integer, default=0)
    fix_attempts: Mapped[int] = mapped_column(sa.Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(sa.Text)
    final_path: Mapped[str | None] = mapped_column(sa.Text)

    __table_args__ = (
        UniqueConstraint("video_id", "idx"),
        CheckConstraint(
            "start_state_json IS NULL OR json_valid(start_state_json)", name="start_state_json"
        ),
        CheckConstraint(
            "storyboard_json IS NULL OR json_valid(storyboard_json)", name="storyboard_json"
        ),
        {"sqlite_autoincrement": True},
    )


# --- 3.4 tests --------------------------------------------------------------------------------


class Test(_Timestamps, Base):
    __tablename__ = "tests"
    __test__ = False  # not a pytest class

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    topic_id: Mapped[int] = mapped_column(ForeignKey("topics.id", ondelete="CASCADE"), index=True)
    mode: Mapped[TestMode] = mapped_column(enum_column(TestMode, "test_mode"))
    difficulty: Mapped[Difficulty] = mapped_column(enum_column(Difficulty, "difficulty"))
    question_types: Mapped[list[str]] = mapped_column(JSONText)
    user_prompt: Mapped[str | None] = mapped_column(sa.Text)
    status: Mapped[TestStatus] = mapped_column(enum_column(TestStatus, "test_status"))
    score: Mapped[int | None] = mapped_column(sa.Integer)
    model: Mapped[str] = mapped_column(sa.Text)
    prompt_version: Mapped[str | None] = mapped_column(sa.Text)
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    evaluated_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    __table_args__ = (
        json_valid("question_types", "tests"),
        CheckConstraint("score IS NULL OR score BETWEEN 0 AND 5", name="score"),
        {"sqlite_autoincrement": True},
    )


class TestQuestion(_Created, Base):
    __tablename__ = "test_questions"
    __test__ = False

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    test_id: Mapped[int] = mapped_column(ForeignKey("tests.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(sa.Integer)
    type: Mapped[QuestionType] = mapped_column(enum_column(QuestionType, "question_type"))
    objective: Mapped[str] = mapped_column(sa.Text)
    stem: Mapped[str] = mapped_column(sa.Text)
    options: Mapped[list[str] | None] = mapped_column(JSONText)
    correct_index: Mapped[int | None] = mapped_column(sa.Integer)
    distractor_notes: Mapped[list[str] | None] = mapped_column(JSONText)
    solution_code: Mapped[str | None] = mapped_column(sa.Text)
    answer_value: Mapped[float | None] = mapped_column(sa.Float)
    decimals: Mapped[int | None] = mapped_column(sa.Integer)
    abs_tol: Mapped[float | None] = mapped_column(sa.Float)
    rel_tol: Mapped[float | None] = mapped_column(sa.Float)
    reference_answer: Mapped[str | None] = mapped_column(sa.Text)
    rubric: Mapped[list[str] | None] = mapped_column(JSONText)

    __table_args__ = (
        UniqueConstraint("test_id", "position"),
        CheckConstraint("position BETWEEN 0 AND 4", name="position"),
        CheckConstraint(
            "type <> 'multiple_choice' OR (options IS NOT NULL AND json_valid(options) "
            "AND correct_index BETWEEN 0 AND 3)",
            name="mc_fields",
        ),
        CheckConstraint(
            "type <> 'numerical' OR (solution_code IS NOT NULL AND answer_value IS NOT NULL "
            "AND decimals IS NOT NULL AND abs_tol IS NOT NULL AND rel_tol IS NOT NULL)",
            name="numerical_fields",
        ),
        CheckConstraint(
            "type <> 'theoretical' OR (reference_answer IS NOT NULL AND rubric IS NOT NULL "
            "AND json_valid(rubric))",
            name="theoretical_fields",
        ),
        {"sqlite_autoincrement": True},
    )


class TestAnswer(_Timestamps, Base):
    __tablename__ = "test_answers"
    __test__ = False

    question_id: Mapped[int] = mapped_column(
        ForeignKey("test_questions.id", ondelete="CASCADE"), primary_key=True
    )
    choice_index: Mapped[int | None] = mapped_column(sa.Integer)
    text: Mapped[str | None] = mapped_column(sa.Text)
    is_correct: Mapped[bool | None] = mapped_column(sa.Boolean)
    judge_points: Mapped[Any | None] = mapped_column(JSONText)
    judge_justification: Mapped[str | None] = mapped_column(sa.Text)

    __table_args__ = (
        CheckConstraint("judge_points IS NULL OR json_valid(judge_points)", name="judge_points"),
        CheckConstraint("choice_index IS NOT NULL OR text IS NOT NULL", name="answered"),
    )


# --- 3.5 chat ---------------------------------------------------------------------------------


class ChatSession(_Created, Base):
    __tablename__ = "chat_sessions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    topic_id: Mapped[int] = mapped_column(ForeignKey("topics.id", ondelete="CASCADE"), unique=True)

    __table_args__ = {"sqlite_autoincrement": True}


class ChatMessage(_Timestamps, Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("chat_sessions.id", ondelete="CASCADE"))
    role: Mapped[ChatRole] = mapped_column(enum_column(ChatRole, "chat_role"))
    kind: Mapped[ChatKind] = mapped_column(enum_column(ChatKind, "chat_kind"))
    status: Mapped[ChatStatus] = mapped_column(enum_column(ChatStatus, "chat_status"))
    content: Mapped[str] = mapped_column(sa.Text)
    display_text: Mapped[str | None] = mapped_column(sa.Text)
    reply_to_id: Mapped[int | None] = mapped_column(
        ForeignKey("chat_messages.id", ondelete="CASCADE")
    )
    test_question_id: Mapped[int | None] = mapped_column(
        ForeignKey("test_questions.id", ondelete="SET NULL")
    )
    model: Mapped[str | None] = mapped_column(sa.Text)
    prompt_version: Mapped[str | None] = mapped_column(sa.Text)

    __table_args__ = (
        Index("ix_chat_messages_session_order", "session_id", "id"),
        CheckConstraint(
            "(kind IN ('question','explain_request') AND role = 'user' "
            "AND status IN ('pending','waiting','answered','failed')) "
            "OR (kind = 'answer' AND role = 'assistant' AND status IN ('held','visible')) "
            "OR (kind = 'concept_check' AND role = 'assistant' AND status = 'shown')",
            name="kind_status",
        ),
        {"sqlite_autoincrement": True},
    )


class ChatConcept(_Created, Base):
    __tablename__ = "chat_concepts"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("chat_messages.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(sa.Integer)
    title: Mapped[str] = mapped_column(sa.Text)
    match_key: Mapped[str] = mapped_column(sa.Text)
    started_topic_id: Mapped[int | None] = mapped_column(
        ForeignKey("topics.id", ondelete="SET NULL")
    )

    __table_args__ = (UniqueConstraint("message_id", "position"), {"sqlite_autoincrement": True})


# --- 3.7 jobs, 3.8 llm_calls ------------------------------------------------------------------


class Job(_Timestamps, Base):
    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    kind: Mapped[JobKind] = mapped_column(enum_column(JobKind, "job_kind"))
    topic_id: Mapped[int] = mapped_column(ForeignKey("topics.id", ondelete="CASCADE"))
    video_id: Mapped[int | None] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"))
    test_id: Mapped[int | None] = mapped_column(ForeignKey("tests.id", ondelete="CASCADE"))
    chat_message_id: Mapped[int | None] = mapped_column(
        ForeignKey("chat_messages.id", ondelete="CASCADE")
    )
    status: Mapped[JobStatus] = mapped_column(enum_column(JobStatus, "job_status"), index=True)
    stage: Mapped[str | None] = mapped_column(sa.Text)
    stage_outputs: Mapped[dict[str, Any]] = mapped_column(JSONText, default=dict)
    error_kind: Mapped[str | None] = mapped_column(sa.Text)
    error_message: Mapped[str | None] = mapped_column(sa.Text)
    attempt: Mapped[int] = mapped_column(sa.Integer, default=1)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    __table_args__ = (
        json_valid("stage_outputs", "jobs"),
        # Exactly the target column of the kind is set (backend.md §3.7).
        CheckConstraint(
            "(kind = 'explanation' AND video_id IS NULL AND test_id IS NULL "
            "AND chat_message_id IS NULL) "
            "OR (kind = 'video' AND video_id IS NOT NULL AND test_id IS NULL "
            "AND chat_message_id IS NULL) "
            "OR (kind IN ('test_generation','test_evaluation') AND test_id IS NOT NULL "
            "AND video_id IS NULL AND chat_message_id IS NULL) "
            "OR (kind = 'chat_answer' AND chat_message_id IS NOT NULL AND video_id IS NULL "
            "AND test_id IS NULL)",
            name="target",
        ),
        Index(
            "ux_job_explanation",
            "topic_id",
            unique=True,
            sqlite_where=sa.text("kind = 'explanation'"),
        ),
        Index("ux_job_video", "video_id", unique=True, sqlite_where=sa.text("kind = 'video'")),
        Index(
            "ux_job_test",
            "test_id",
            "kind",
            unique=True,
            sqlite_where=sa.text("test_id IS NOT NULL"),
        ),
        Index(
            "ux_job_chat",
            "chat_message_id",
            unique=True,
            sqlite_where=sa.text("kind = 'chat_answer'"),
        ),
        {"sqlite_autoincrement": True},
    )


class LlmCall(_Created, Base):
    __tablename__ = "llm_calls"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    job_id: Mapped[int | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    step: Mapped[str] = mapped_column(sa.Text)
    provider: Mapped[str] = mapped_column(sa.Text)
    model: Mapped[str] = mapped_column(sa.Text)
    prompt_version: Mapped[str | None] = mapped_column(sa.Text)
    input_tokens: Mapped[int | None] = mapped_column(sa.Integer)
    output_tokens: Mapped[int | None] = mapped_column(sa.Integer)
    cost_usd: Mapped[float | None] = mapped_column(sa.Float)
    latency_ms: Mapped[int] = mapped_column(sa.Integer)
    outcome: Mapped[CallOutcomeEnum] = mapped_column(enum_column(CallOutcomeEnum, "call_outcome"))
    request_json: Mapped[str | None] = mapped_column(sa.Text)
    response_text: Mapped[str | None] = mapped_column(sa.Text)

    __table_args__ = (
        Index("ix_llm_calls_step_created", "step", "created_at"),
        {"sqlite_autoincrement": True},
    )
