// frontend.md §8, §11: each event → the right cache actions; the video-ready check; the
// connection state and the reopen after a hard close.
import { QueryClient } from "@tanstack/react-query";

import type { Video } from "@/api/types";
import {
  applyPlan,
  openEventStream,
  planEvent,
  REOPEN_DELAYS_MS,
  setConnectionState,
  type EventPlan,
} from "@/lib/events";
import { qk } from "@/lib/queryKeys";
import { FakeEventSource } from "@/test/FakeEventSource";

afterEach(() => setConnectionState("connecting"));

describe("planEvent", () => {
  test("topic.updated → the list and the topic", () => {
    expect(planEvent({ type: "topic.updated", id: 3 })).toEqual<EventPlan>({
      invalidate: [qk.topics.list(), qk.topics.detail(3)],
      remove: [],
    });
  });

  test("topic.deleted → everything under the topic removed, the list refetched", () => {
    expect(planEvent({ type: "topic.deleted", id: 3 })).toEqual<EventPlan>({
      invalidate: [qk.topics.list()],
      remove: [qk.topics.detail(3)],
      topicDeleted: 3,
    });
  });

  test("video.updated → the list (busy sign) and the ready check of that topic", () => {
    expect(planEvent({ type: "video.updated", id: 7, topic_id: 3 })).toEqual<EventPlan>({
      invalidate: [qk.topics.list()],
      remove: [],
      videoCheck: { videoId: 7, topicId: 3 },
    });
  });

  test("test.updated → the topic's tests, the test, its result and the list", () => {
    expect(planEvent({ type: "test.updated", id: 5, topic_id: 3 })).toEqual<EventPlan>({
      invalidate: [qk.tests(3), qk.test(5), qk.result(5), qk.topics.list()],
      remove: [],
    });
  });

  test("chat.updated → the topic's chat", () => {
    expect(planEvent({ type: "chat.updated", topic_id: 3 })).toEqual<EventPlan>({
      invalidate: [qk.chat(3)],
      remove: [],
    });
  });

  test("llm.status → written into the cache, no refetch", () => {
    expect(planEvent({ type: "llm.status", status: "rate_limited" })).toEqual<EventPlan>({
      invalidate: [],
      remove: [],
      llmStatus: "rate_limited",
    });
  });

  test("keys under a topic all start with [topics, id], so one remove drops them", () => {
    for (const key of [qk.videos(3), qk.tests(3), qk.chat(3), qk.topics.deleteImpact(3)]) {
      expect(key.slice(0, 2)).toEqual(qk.topics.detail(3));
    }
  });
});

function video(id: number, status: Video["status"]): Video {
  return {
    id,
    topic_id: 3,
    status,
    user_prompt: null,
    model: "gpt-5",
    duration_s: null,
    created_at: "2026-12-06T10:00:00Z",
    error: null,
    url: null,
    subtitles_url: null,
  };
}

describe("applyPlan", () => {
  const effects = () => ({ onTopicDeleted: vi.fn(), onVideoReady: vi.fn() });

  test("a video that turns ready shows the toast once", async () => {
    const client = new QueryClient();
    client.setQueryData(qk.videos(3), [video(7, "generating")]);
    const fx = effects();
    const plan = planEvent({ type: "video.updated", id: 7, topic_id: 3 });
    await applyPlan(plan, client, fx, async () => [video(7, "ready")]);
    expect(fx.onVideoReady).toHaveBeenCalledWith(video(7, "ready"));
    // The same event again: it was ready before, so no second toast.
    await applyPlan(plan, client, fx, async () => [video(7, "ready")]);
    expect(fx.onVideoReady).toHaveBeenCalledOnce();
  });

  test("ready with no cached list (another topic open) still toasts (US-20)", async () => {
    const fx = effects();
    const plan = planEvent({ type: "video.updated", id: 7, topic_id: 3 });
    await applyPlan(plan, new QueryClient(), fx, async () => [video(7, "ready")]);
    expect(fx.onVideoReady).toHaveBeenCalledOnce();
  });

  test("a video that failed shows no ready toast", async () => {
    const fx = effects();
    const plan = planEvent({ type: "video.updated", id: 7, topic_id: 3 });
    await applyPlan(plan, new QueryClient(), fx, async () => [video(7, "failed")]);
    expect(fx.onVideoReady).not.toHaveBeenCalled();
  });

  test("topic.deleted removes the topic's cached data and reports it", async () => {
    const client = new QueryClient();
    client.setQueryData(qk.topics.detail(3), { id: 3 });
    client.setQueryData(qk.videos(3), []);
    client.setQueryData(qk.topics.detail(4), { id: 4 });
    const fx = effects();
    await applyPlan(planEvent({ type: "topic.deleted", id: 3 }), client, fx, async () => []);
    expect(client.getQueryData(qk.topics.detail(3))).toBeUndefined();
    expect(client.getQueryData(qk.videos(3))).toBeUndefined();
    expect(client.getQueryData(qk.topics.detail(4))).toEqual({ id: 4 });
    expect(fx.onTopicDeleted).toHaveBeenCalledWith(3);
  });

  test("llm.status is written into the cache", async () => {
    const client = new QueryClient();
    await applyPlan(
      planEvent({ type: "llm.status", status: "quota_exceeded" }),
      client,
      effects(),
      async () => [],
    );
    expect(client.getQueryData(qk.llmStatus)).toBe("quota_exceeded");
  });
});

describe("openEventStream", () => {
  test("events reach the handler; a drop and reconnect refetches everything", () => {
    const client = new QueryClient();
    const invalidate = vi.spyOn(client, "invalidateQueries");
    const onEvent = vi.fn();
    const stop = openEventStream(client, { onEvent, onClosed: vi.fn() });
    const source = FakeEventSource.latest();
    source.open();
    expect(invalidate).not.toHaveBeenCalled(); // the first open has nothing to catch up on
    source.emit({ type: "chat.updated", topic_id: 3 });
    expect(onEvent).toHaveBeenCalledWith({ type: "chat.updated", topic_id: 3 });
    source.fail(); // the browser reconnects by itself
    source.open();
    expect(invalidate).toHaveBeenCalledWith();
    stop();
  });

  test("a hard close re-checks the session and reopens with backoff", () => {
    vi.useFakeTimers();
    try {
      const onClosed = vi.fn();
      const stop = openEventStream(new QueryClient(), { onEvent: vi.fn(), onClosed });
      FakeEventSource.latest().fail(true);
      expect(onClosed).toHaveBeenCalledOnce();
      expect(FakeEventSource.instances).toHaveLength(1);
      vi.advanceTimersByTime(REOPEN_DELAYS_MS[0] ?? 0);
      expect(FakeEventSource.instances).toHaveLength(2);
      stop();
      FakeEventSource.latest().fail(true);
      vi.advanceTimersByTime(60_000);
      expect(FakeEventSource.instances).toHaveLength(2); // stopped: no reopen
    } finally {
      vi.useRealTimers();
    }
  });

  test("garbage on the stream is ignored", () => {
    const onEvent = vi.fn();
    const stop = openEventStream(new QueryClient(), { onEvent, onClosed: vi.fn() });
    FakeEventSource.latest().onmessage?.(new MessageEvent("message", { data: "not json" }));
    expect(onEvent).not.toHaveBeenCalled();
    stop();
  });
});
