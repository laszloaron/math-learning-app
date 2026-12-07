// Test data hooks (frontend.md §5.1, Epic 6). The test's state changes in background jobs; the
// SSE `test.updated` event invalidates `tests(topicId)` and `result(id)` (lib/events.ts).
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, data } from "@/api/client";
import type { AnswerIn, Difficulty, QuestionType, TestMode } from "@/api/types";
import { qk } from "@/lib/queryKeys";

export function useTests(topicId: number, enabled = true) {
  return useQuery({
    queryKey: qk.tests(topicId),
    queryFn: async ({ signal }) =>
      data(
        await api.GET("/api/topics/{topic_id}/tests", {
          params: { path: { topic_id: topicId } },
          signal,
        }),
      ),
    enabled,
  });
}

/** Only for an `evaluated` test: before that the backend has no result to give. */
export function useTestResult(testId: number, enabled = true) {
  return useQuery({
    queryKey: qk.result(testId),
    queryFn: async ({ signal }) =>
      data(
        await api.GET("/api/tests/{test_id}/result", {
          params: { path: { test_id: testId } },
          signal,
        }),
      ),
    enabled,
  });
}

/**
 * `POST …/open` (backend.md §6.6): starts the test (`in_progress`) and returns the questions and
 * the saved answers. A mutation, run once per mount: a refetch would reopen the test, and an
 * exam that is opened again is evaluated (409).
 */
export function useOpenTest() {
  return useMutation({
    mutationFn: async (testId: number) =>
      data(await api.POST("/api/tests/{test_id}/open", { params: { path: { test_id: testId } } })),
    meta: { inline: true },
  });
}

export interface CreateTestInput {
  question_types: QuestionType[];
  mode: TestMode;
  difficulty: Difficulty;
  user_prompt: string | null;
  model: string;
}

/** US-26. The backend remembers the model as the learner's last test model. */
export function useCreateTest(topicId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: CreateTestInput) =>
      data(
        await api.POST("/api/topics/{topic_id}/tests", {
          params: { path: { topic_id: topicId } },
          body,
        }),
      ),
    meta: { inline: true },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: qk.tests(topicId) });
      void queryClient.invalidateQueries({ queryKey: qk.topics.list() });
      void queryClient.invalidateQueries({ queryKey: qk.settings });
    },
  });
}

/**
 * The full answer set (a cleared answer is sent with nulls). A plain function, not a mutation:
 * `useAnswerDraft` calls it on its debounce and shows the save state itself, so a failed save
 * doesn't toast on every keystroke.
 */
export async function saveAnswers(testId: number, answers: AnswerIn[]): Promise<void> {
  data(
    await api.PUT("/api/tests/{test_id}/answers", {
      params: { path: { test_id: testId } },
      body: { answers },
    }),
  );
}

export async function sendHeartbeat(testId: number): Promise<void> {
  data(await api.POST("/api/tests/{test_id}/heartbeat", { params: { path: { test_id: testId } } }));
}

/**
 * The `pagehide` beacon (backend.md §6.6): `sendBeacon` is delivered during unload, where a
 * fetch is often cancelled. Same origin, so the session cookie goes with it.
 */
export function sendLeaveBeacon(testId: number, answers: AnswerIn[]): boolean {
  const body = new Blob([JSON.stringify({ answers })], { type: "application/json" });
  return navigator.sendBeacon(`/api/tests/${testId}/leave`, body);
}

/** *Evaluate* with the latest answers in the same call, so no pending save can race it. */
export function useEvaluateTest(topicId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ testId, answers }: { testId: number; answers: AnswerIn[] }) =>
      data(
        await api.POST("/api/tests/{test_id}/evaluate", {
          params: { path: { test_id: testId } },
          body: { answers },
        }),
      ),
    // The panel and the exam show the error where the learner clicked.
    meta: { inline: true },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: qk.tests(topicId) });
      void queryClient.invalidateQueries({ queryKey: qk.topics.list() });
    },
  });
}

/** A failed generation or a failed evaluation (the answers are kept). */
export function useRetryTest(topicId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (testId: number) =>
      data(await api.POST("/api/tests/{test_id}/retry", { params: { path: { test_id: testId } } })),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: qk.tests(topicId) });
      void queryClient.invalidateQueries({ queryKey: qk.topics.list() });
    },
  });
}

/**
 * US-31: sends the explain message to the topic's Q&A (started if there is none). The answer is
 * the chat, written to its cache; the caller opens the panel.
 */
export function useExplainQuestion(topicId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ questionId, model }: { questionId: number; model: string }) =>
      data(
        await api.POST("/api/tests/questions/{question_id}/explain", {
          params: { path: { question_id: questionId } },
          body: { model },
        }),
      ),
    onSuccess: (chat) => queryClient.setQueryData(qk.chat(topicId), chat),
  });
}
