// Q&A data hooks (frontend.md §5.1, Epic 7). Every call answers the whole chat, which is written
// to the cache; the answer itself arrives later through `chat.updated` (SSE).
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, data } from "@/api/client";
import type { Chat } from "@/api/types";
import { qk } from "@/lib/queryKeys";

export function useChat(topicId: number | null) {
  return useQuery({
    queryKey: qk.chat(topicId ?? 0),
    queryFn: async ({ signal }) =>
      data(
        await api.GET("/api/topics/{topic_id}/chat", {
          params: { path: { topic_id: topicId as number } },
          signal,
        }),
      ),
    enabled: topicId !== null,
  });
}

function useChatMutation<V>(topicId: number, call: (vars: V) => Promise<Chat>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: call,
    onSuccess: (chat) => queryClient.setQueryData(qk.chat(topicId), chat),
  });
}

/** US-32. The backend remembers the model as the learner's last chat model (settings). */
export function useAsk(topicId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: { text: string; model: string }) =>
      data(
        await api.POST("/api/topics/{topic_id}/chat/messages", {
          params: { path: { topic_id: topicId } },
          body,
        }),
      ),
    onSuccess: (chat) => {
      queryClient.setQueryData(qk.chat(topicId), chat);
      void queryClient.invalidateQueries({ queryKey: qk.settings });
    },
  });
}

/** US-35/36: *Continue* shows the held answer of the waiting question. No LLM call. */
export function useContinue(topicId: number) {
  return useChatMutation(topicId, async (questionId: number) =>
    data(
      await api.POST("/api/topics/{topic_id}/chat/messages/{message_id}/continue", {
        params: { path: { topic_id: topicId, message_id: questionId } },
      }),
    ),
  );
}

/** A failed answer is retried in place (frontend.md §12): only the last question. */
export function useRetryQuestion(topicId: number) {
  return useChatMutation(topicId, async (questionId: number) =>
    data(
      await api.POST("/api/topics/{topic_id}/chat/messages/{message_id}/retry", {
        params: { path: { topic_id: topicId, message_id: questionId } },
      }),
    ),
  );
}

/** US-34: closing deletes the session. */
export function useCloseChat(topicId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      await api.DELETE("/api/topics/{topic_id}/chat", {
        params: { path: { topic_id: topicId } },
      });
    },
    onSuccess: () =>
      queryClient.setQueryData<Chat>(qk.chat(topicId), { topic_id: topicId, messages: [] }),
  });
}
