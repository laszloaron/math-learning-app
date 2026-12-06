"""Read-only view classes (docs/backend.md §4).

They sit on `ViewBase`, a separate metadata, so `create_all` and autogenerate never touch them.
The SQL is in the migrations (`VIEWS_SQL` below is used by them, so it is written once).
"""

from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.db.models import UTCDateTime


class ViewBase(DeclarativeBase):
    pass


VIEWS_SQL: dict[str, str] = {
    "v_topic_summary": """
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
FROM topics t""",
    "v_prerequisite": """
CREATE VIEW v_prerequisite AS
SELECT p.id, p.topic_id, p.position, p.title, p.match_key, p.reason,
       CASE WHEN p.linked_topic_id IS NOT NULL THEN 'linked'
            WHEN p.link_deleted_at IS NOT NULL THEN 'link_deleted'
            WHEN p.is_known THEN 'known'
            ELSE 'open' END AS state,
       p.linked_topic_id,
       lt.title AS linked_topic_title
FROM prerequisites p
LEFT JOIN topics lt ON lt.id = p.linked_topic_id""",
    "v_topic_lineage": """
CREATE VIEW v_topic_lineage AS
WITH RECURSIVE chain(topic_id, ancestor_id, depth) AS (
    SELECT id, created_from_topic_id, 1 FROM topics WHERE created_from_topic_id IS NOT NULL
    UNION ALL
    SELECT c.topic_id, t.created_from_topic_id, c.depth + 1
    FROM chain c JOIN topics t ON t.id = c.ancestor_id
    WHERE t.created_from_topic_id IS NOT NULL AND c.depth < 20
)
SELECT topic_id, ancestor_id, depth FROM chain""",
    "v_test_summary": """
CREATE VIEW v_test_summary AS
SELECT s.id, s.topic_id, s.mode, s.difficulty, s.status, s.score, s.created_at,
       (SELECT COUNT(*) FROM test_answers a JOIN test_questions q ON q.id = a.question_id
        WHERE q.test_id = s.id) AS answered_count
FROM tests s""",
    "v_test_question_public": """
CREATE VIEW v_test_question_public AS
SELECT id, test_id, position, type, stem, options FROM test_questions""",
    "v_chat_skipped_concept": """
CREATE VIEW v_chat_skipped_concept AS
SELECT DISTINCT q.session_id, c.match_key
FROM chat_concepts c
JOIN chat_messages cc ON cc.id = c.message_id
JOIN chat_messages q  ON q.id = cc.reply_to_id
WHERE q.status = 'answered'""",
    "v_topic_incoming_link": """
CREATE VIEW v_topic_incoming_link AS
SELECT p.linked_topic_id AS topic_id, t.id AS from_topic_id, t.title AS from_topic_title
FROM prerequisites p JOIN topics t ON t.id = p.topic_id
WHERE p.linked_topic_id IS NOT NULL""",
    "v_llm_usage": """
CREATE VIEW v_llm_usage AS
SELECT step, model, prompt_version,
       COUNT(*) AS calls,
       SUM(outcome <> 'ok') AS failures,
       SUM(input_tokens) AS input_tokens, SUM(output_tokens) AS output_tokens,
       SUM(cost_usd) AS cost_usd,
       AVG(latency_ms) AS avg_latency_ms
FROM llm_calls GROUP BY step, model, prompt_version""",
}


class TopicSummary(ViewBase):
    __tablename__ = "v_topic_summary"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int]
    title: Mapped[str]
    match_key: Mapped[str]
    status: Mapped[str]
    explanation_unlocked: Mapped[bool]
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)
    explanation_busy: Mapped[bool]
    video_active: Mapped[bool]
    video_busy: Mapped[bool]
    test_busy: Mapped[bool]


class PrerequisiteView(ViewBase):
    __tablename__ = "v_prerequisite"

    id: Mapped[int] = mapped_column(primary_key=True)
    topic_id: Mapped[int]
    position: Mapped[int]
    title: Mapped[str]
    match_key: Mapped[str]
    reason: Mapped[str]
    state: Mapped[str]
    linked_topic_id: Mapped[int | None]
    linked_topic_title: Mapped[str | None]


class TopicLineage(ViewBase):
    __tablename__ = "v_topic_lineage"

    topic_id: Mapped[int] = mapped_column(primary_key=True)
    ancestor_id: Mapped[int] = mapped_column(primary_key=True)
    depth: Mapped[int]


class TestSummary(ViewBase):
    __tablename__ = "v_test_summary"
    __test__ = False

    id: Mapped[int] = mapped_column(primary_key=True)
    topic_id: Mapped[int]
    mode: Mapped[str]
    difficulty: Mapped[str]
    status: Mapped[str]
    score: Mapped[int | None]
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)
    answered_count: Mapped[int]


class TestQuestionPublic(ViewBase):
    """Questions without the key columns (answer secrecy, backend.md §4)."""

    __tablename__ = "v_test_question_public"
    __test__ = False

    id: Mapped[int] = mapped_column(primary_key=True)
    test_id: Mapped[int]
    position: Mapped[int]
    type: Mapped[str]
    stem: Mapped[str]
    options: Mapped[str | None] = mapped_column(sa.Text)  # JSON text


class ChatSkippedConcept(ViewBase):
    __tablename__ = "v_chat_skipped_concept"

    session_id: Mapped[int] = mapped_column(primary_key=True)
    match_key: Mapped[str] = mapped_column(primary_key=True)


class TopicIncomingLink(ViewBase):
    __tablename__ = "v_topic_incoming_link"

    topic_id: Mapped[int] = mapped_column(primary_key=True)
    from_topic_id: Mapped[int] = mapped_column(primary_key=True)
    from_topic_title: Mapped[str]
