"""`ChatService` (backend.md §3.5, §6.6): held answers, *Continue*, the one-in-flight rule, retry
of the last failed question, the history sent to the model, closing."""

import pytest

from app.container import AppContainer
from app.domain.enums import ChatStatus
from app.domain.errors import Conflict, InvalidState, NotFound
from app.llm.errors import LLMRateLimited
from tests.builders import MODEL, ready_topic, settle
from tests.conftest import make_user
from tests.fakes import FakeFactory

NO_CONCEPTS = {"prerequisites": []}
ONE_CONCEPT = {"prerequisites": [{"title": "Cosine Similarity", "reason": "Used in the answer."}]}


async def test_answer_without_concepts_is_visible(
    container: AppContainer, fake_factory: FakeFactory
) -> None:
    user = await make_user(container)
    topic_id = await ready_topic(container, user.id)
    fake_factory.script.add("chat.answer", "It sums the products.").add("chat.extract", NO_CONCEPTS)
    await container.chat.ask(user.id, topic_id, "What is it?", MODEL)
    await settle(container.runner)
    view = await container.chat.get(user.id, topic_id)
    assert [(m.kind, m.status) for m in view.messages] == [
        ("question", ChatStatus.ANSWERED),
        ("answer", ChatStatus.VISIBLE),
    ]


async def test_answer_with_concepts_is_held_until_continue(
    container: AppContainer, fake_factory: FakeFactory
) -> None:
    user = await make_user(container)
    topic_id = await ready_topic(container, user.id)
    fake_factory.script.add("chat.answer", "Secret answer.").add("chat.extract", ONE_CONCEPT)
    await container.chat.ask(user.id, topic_id, "How is it used?", MODEL)
    await settle(container.runner)

    view = await container.chat.get(user.id, topic_id)
    assert "Secret answer." not in [m.text for m in view.messages]  # held: never returned
    question, check = view.messages
    assert question.status == ChatStatus.WAITING
    assert check.kind == "concept_check"
    assert [c.title for c in check.concepts] == ["Cosine Similarity"]

    # A new question while one is waiting: 409.
    with pytest.raises(Conflict):
        await container.chat.ask(user.id, topic_id, "Another?", MODEL)

    view = await container.chat.continue_(user.id, topic_id, question.id)
    assert "Secret answer." in [m.text for m in view.messages]

    # The continued concept is skipped from now on (v_chat_skipped_concept).
    fake_factory.script.add("chat.answer", "Second.").add("chat.extract", ONE_CONCEPT)
    await container.chat.ask(user.id, topic_id, "More?", MODEL)
    await settle(container.runner)
    statuses = [m.status for m in (await container.chat.get(user.id, topic_id)).messages]
    assert statuses[-2:] == [ChatStatus.ANSWERED, ChatStatus.VISIBLE]


async def test_history_has_only_visible_pairs(
    container: AppContainer, fake_factory: FakeFactory
) -> None:
    user = await make_user(container)
    topic_id = await ready_topic(container, user.id)
    fake_factory.script.add("chat.answer", "First answer.").add("chat.extract", NO_CONCEPTS)
    await container.chat.ask(user.id, topic_id, "First?", MODEL)
    await settle(container.runner)
    fake_factory.script.add("chat.answer", "Second answer.").add("chat.extract", NO_CONCEPTS)
    await container.chat.ask(user.id, topic_id, "Second?", MODEL)
    await settle(container.runner)
    prompt = fake_factory.script.prompts["chat.answer"][-1]
    contents = [m.content for m in prompt.messages]
    assert contents[1] == "First answer."
    assert "Second?" in contents[-1]
    assert prompt.messages[0].role == "user" and "First?" in contents[0]


async def test_failed_question_is_retried_in_place(
    container: AppContainer, fake_factory: FakeFactory
) -> None:
    user = await make_user(container)
    topic_id = await ready_topic(container, user.id)
    fake_factory.script.add("chat.answer", LLMRateLimited())
    view = await container.chat.ask(user.id, topic_id, "Why?", MODEL)
    await settle(container.runner)
    view = await container.chat.get(user.id, topic_id)
    (question,) = view.messages
    assert question.status == ChatStatus.FAILED and question.error

    fake_factory.script.add("chat.answer", "Because.").add("chat.extract", NO_CONCEPTS)
    await container.chat.retry(user.id, topic_id, question.id)
    await settle(container.runner)
    view = await container.chat.get(user.id, topic_id)
    assert [m.text for m in view.messages] == ["Why?", "Because."]  # no duplicate question

    with pytest.raises(InvalidState):  # only a failed message can be retried
        await container.chat.retry(user.id, topic_id, question.id)


async def test_needs_an_unlocked_explanation(container: AppContainer) -> None:
    user = await make_user(container)
    topic_id = await ready_topic(container, user.id)
    async with container.uow.write() as w:
        topic = await w.topics.get(user.id, topic_id)
        assert topic is not None
        topic.explanation_unlocked = False
        await w.commit()
    with pytest.raises(InvalidState):
        await container.chat.ask(user.id, topic_id, "Why?", MODEL)


async def test_other_learner_gets_404(container: AppContainer) -> None:
    owner = await make_user(container, "owner")
    other = await make_user(container, "other")
    topic_id = await ready_topic(container, owner.id)
    with pytest.raises(NotFound):
        await container.chat.get(other.id, topic_id)
    with pytest.raises(NotFound):
        await container.chat.ask(other.id, topic_id, "Why?", MODEL)


async def test_close_deletes_the_session(
    container: AppContainer, fake_factory: FakeFactory
) -> None:
    user = await make_user(container)
    topic_id = await ready_topic(container, user.id)
    fake_factory.script.add("chat.answer", "A.").add("chat.extract", NO_CONCEPTS)
    await container.chat.ask(user.id, topic_id, "Q?", MODEL)
    await settle(container.runner)
    await container.chat.close(user.id, topic_id)
    assert (await container.chat.get(user.id, topic_id)).messages == []
