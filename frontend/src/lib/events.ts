// Live updates (frontend.md §8, architecture.md §6 "Live status"). One EventSource per tab; each
// event becomes cache updates through `planEvent`, a pure function (unit-tested), and
// `applyPlan`, which runs the plan against the QueryClient. Side effects the app owns (navigate,
// toast, the pinned practice test) are passed in as callbacks, because lib/ is the bottom layer.
//
// The event types are not in the OpenAPI schema (SSE has no schema there); this union follows
// backend/src/app/events/bus.py: events carry IDs, not data.
import type { QueryClient, QueryKey } from "@tanstack/react-query";
import { useSyncExternalStore } from "react";

import type { LlmStatus, Video } from "@/api/types";
import { qk } from "@/lib/queryKeys";

export type AppEvent =
  | { type: "topic.updated"; id: number }
  | { type: "topic.deleted"; id: number }
  | { type: "video.updated"; id: number; topic_id: number }
  | { type: "test.updated"; id: number; topic_id: number }
  | { type: "chat.updated"; topic_id: number }
  | { type: "llm.status"; status: LlmStatus };

export interface EventPlan {
  invalidate: QueryKey[];
  remove: QueryKey[];
  llmStatus?: LlmStatus;
  topicDeleted?: number;
  /** Refetch this topic's videos and compare: a video that became ready gets a toast (US-20). */
  videoCheck?: { videoId: number; topicId: number };
}

export function planEvent(event: AppEvent): EventPlan {
  const plan: EventPlan = { invalidate: [], remove: [] };
  switch (event.type) {
    case "topic.updated":
      plan.invalidate.push(qk.topics.list(), qk.topics.detail(event.id));
      break;
    case "topic.deleted":
      plan.remove.push(qk.topics.detail(event.id));
      plan.invalidate.push(qk.topics.list());
      plan.topicDeleted = event.id;
      break;
    case "video.updated":
      plan.invalidate.push(qk.topics.list());
      plan.videoCheck = { videoId: event.id, topicId: event.topic_id };
      break;
    case "test.updated":
      plan.invalidate.push(
        qk.tests(event.topic_id),
        qk.test(event.id),
        qk.result(event.id),
        qk.topics.list(),
      );
      break;
    case "chat.updated":
      plan.invalidate.push(qk.chat(event.topic_id));
      break;
    case "llm.status":
      plan.llmStatus = event.status;
      break;
  }
  return plan;
}

export interface EventEffects {
  onTopicDeleted: (topicId: number) => void;
  onVideoReady: (video: Video) => void;
}

export async function applyPlan(
  plan: EventPlan,
  queryClient: QueryClient,
  effects: EventEffects,
  fetchVideos: (topicId: number) => Promise<Video[]>,
): Promise<void> {
  for (const key of plan.remove) queryClient.removeQueries({ queryKey: key });
  if (plan.llmStatus) queryClient.setQueryData(qk.llmStatus, plan.llmStatus);
  if (plan.topicDeleted !== undefined) effects.onTopicDeleted(plan.topicDeleted);
  await Promise.all(plan.invalidate.map((key) => queryClient.invalidateQueries({ queryKey: key })));
  if (plan.videoCheck) {
    const { videoId, topicId } = plan.videoCheck;
    const key = qk.videos(topicId);
    const before = queryClient.getQueryData<Video[]>(key)?.find((v) => v.id === videoId);
    const videos = await queryClient.fetchQuery({
      queryKey: key,
      queryFn: () => fetchVideos(topicId),
      staleTime: 0,
    });
    const after = videos.find((v) => v.id === videoId);
    // An event is sent on a status change, so `ready` now and not `ready` before (or unknown,
    // when the list was never loaded) means it just finished.
    if (after?.status === "ready" && before?.status !== "ready") effects.onVideoReady(after);
  }
}

export function parseEvent(raw: string): AppEvent | null {
  try {
    const value = JSON.parse(raw) as { type?: unknown };
    return typeof value.type === "string" ? (value as AppEvent) : null;
  } catch {
    return null;
  }
}

// --- Connection state: "Server not reachable" in the top bar (architecture.md §7). ---

export type ConnectionState = "connecting" | "open" | "reconnecting";

let connection: ConnectionState = "connecting";
const listeners = new Set<() => void>();

export function setConnectionState(next: ConnectionState): void {
  if (next === connection) return;
  connection = next;
  for (const listener of listeners) listener();
}

export function useConnectionState(): ConnectionState {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => connection,
    () => connection,
  );
}

/** Backoff before reopening a stream the browser closed for good (an HTTP error status). */
export const REOPEN_DELAYS_MS = [1_000, 3_000, 10_000, 30_000];

/**
 * Opens the stream and keeps the connection state (frontend.md §8).
 * - After a network error the browser reconnects by itself. After an HTTP error status (a 502
 *   from the proxy while the backend restarts, a 401 when the session expired) it closes the
 *   stream for good, so it is reopened here with backoff, and `onClosed` lets the app re-check
 *   the session (a 401 then sends the learner to /login through the guard).
 * - Events sent while the stream was down are lost, so after every reconnect all active queries
 *   are refetched.
 * Returns the stop function.
 */
export function openEventStream(
  queryClient: QueryClient,
  handlers: { onEvent: (event: AppEvent) => void; onClosed: () => void },
  url = "/api/events",
): () => void {
  let source: EventSource | null = null;
  let lost = false;
  let attempt = 0;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let stopped = false;

  const open = () => {
    source = new EventSource(url, { withCredentials: true });
    source.onopen = () => {
      if (lost) void queryClient.invalidateQueries();
      lost = false;
      attempt = 0;
      setConnectionState("open");
    };
    source.onerror = () => {
      lost = true;
      setConnectionState("reconnecting");
      if (source?.readyState === EventSource.CLOSED && !stopped) {
        handlers.onClosed();
        const delay = REOPEN_DELAYS_MS[Math.min(attempt, REOPEN_DELAYS_MS.length - 1)];
        attempt += 1;
        timer = setTimeout(open, delay);
      }
    };
    source.onmessage = (message: MessageEvent<string>) => {
      const event = parseEvent(message.data);
      if (event) handlers.onEvent(event);
    };
  };

  setConnectionState("connecting");
  open();
  return () => {
    stopped = true;
    clearTimeout(timer);
    source?.close();
    setConnectionState("connecting");
  };
}
