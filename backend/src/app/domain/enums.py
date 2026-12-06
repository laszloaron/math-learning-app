"""Status and kind enums (docs/backend.md §3). Stored as text with a CHECK (§2)."""

from enum import StrEnum


class DetailLevel(StrEnum):
    REFRESH = "refresh"
    FROM_THE_BEGINNING = "from_the_beginning"


class TopicStatus(StrEnum):
    GENERATING = "generating"
    READY = "ready"
    FAILED = "failed"


class PrerequisiteState(StrEnum):
    """Derived in `v_prerequisite` (backend.md §4), never stored."""

    OPEN = "open"
    LINKED = "linked"
    KNOWN = "known"
    LINK_DELETED = "link_deleted"


class VideoStatus(StrEnum):
    QUEUED = "queued"
    GENERATING = "generating"
    READY = "ready"
    FAILED = "failed"


class SceneStatus(StrEnum):
    PLANNED = "planned"
    DESCRIBED = "described"
    CODED = "coded"
    RENDERED = "rendered"
    FAILED = "failed"


class TestMode(StrEnum):
    __test__ = False  # not a pytest test class

    PRACTICE = "practice"
    EXAM = "exam"


class Difficulty(StrEnum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


class TestStatus(StrEnum):
    __test__ = False  # not a pytest test class

    GENERATING = "generating"
    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    EVALUATING = "evaluating"
    EVALUATED = "evaluated"
    GENERATION_FAILED = "generation_failed"
    EVALUATION_FAILED = "evaluation_failed"


class QuestionType(StrEnum):
    MULTIPLE_CHOICE = "multiple_choice"
    NUMERICAL = "numerical"
    THEORETICAL = "theoretical"


class ChatRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"


class ChatKind(StrEnum):
    QUESTION = "question"
    EXPLAIN_REQUEST = "explain_request"
    ANSWER = "answer"
    CONCEPT_CHECK = "concept_check"


class ChatStatus(StrEnum):
    """Per-kind values (backend.md §3.5): learner messages pending → waiting → answered | failed;
    answers held | visible; concept checks shown."""

    PENDING = "pending"
    WAITING = "waiting"
    ANSWERED = "answered"
    FAILED = "failed"
    HELD = "held"
    VISIBLE = "visible"
    SHOWN = "shown"


class JobKind(StrEnum):
    EXPLANATION = "explanation"
    VIDEO = "video"
    TEST_GENERATION = "test_generation"
    TEST_EVALUATION = "test_evaluation"
    CHAT_ANSWER = "chat_answer"


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class KeyStatus(StrEnum):
    VALID = "valid"
    INVALID = "invalid"
    QUOTA_EXCEEDED = "quota_exceeded"


class LLMStatus(StrEnum):
    """The learner's LLM status (architecture.md §5)."""

    CONNECTED = "connected"
    NO_KEY = "no_key"
    KEY_INVALID = "key_invalid"
    QUOTA_EXCEEDED = "quota_exceeded"
    RATE_LIMITED = "rate_limited"
    PROVIDER_UNREACHABLE = "provider_unreachable"


class CallOutcome(StrEnum):
    OK = "ok"
    SCHEMA_ERROR = "schema_error"
    TIMEOUT = "timeout"
    RATE_LIMITED = "rate_limited"
    QUOTA_EXCEEDED = "quota_exceeded"
    KEY_INVALID = "key_invalid"
    UNREACHABLE = "unreachable"
    ERROR = "error"


class ModelPanel(StrEnum):
    """Config panels with a learner-selected model (architecture.md §5, `last_models`)."""

    EXPLANATION = "explanation"
    VIDEO = "video"
    TEST = "test"
    CHAT = "chat"
