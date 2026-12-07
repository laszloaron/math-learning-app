// Prerequisite actions (frontend.md §5.1, Epic 3). The state of each prerequisite is the
// backend's (`v_prerequisite`); the client never derives it.
import { useMutation, useQueryClient } from "@tanstack/react-query";

import { api, data } from "@/api/client";
import { qk } from "@/lib/queryKeys";

/** `…/open` (US-14): an existing topic with that name, or the title to prefill a new one. */
export function useOpenPrerequisiteCall() {
  return useMutation({
    mutationFn: async ({ topicId, pid }: { topicId: number; pid: number }) =>
      data(
        await api.POST("/api/topics/{topic_id}/prerequisites/{pid}/open", {
          params: { path: { topic_id: topicId, pid } },
        }),
      ),
  });
}

/** US-15: "I know this". The answer is the topic (it may now be unlocked, US-16). */
export function useMarkKnown() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ topicId, pid }: { topicId: number; pid: number }) =>
      data(
        await api.PATCH("/api/topics/{topic_id}/prerequisites/{pid}", {
          params: { path: { topic_id: topicId, pid } },
          body: { known: true },
        }),
      ),
    onSuccess: (topic) => {
      queryClient.setQueryData(qk.topics.detail(topic.id), topic);
      void queryClient.invalidateQueries({ queryKey: qk.topics.list() });
    },
  });
}

/**
 * US-16: "I have learnt everything…". A video requested at setup starts now (US-11). Here, not
 * in `topics`: it belongs to the prerequisites (Epic 3), and `topics` renders this feature, so
 * the other way round would be an import cycle.
 */
export function useUnlockTopic() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: number) =>
      data(await api.POST("/api/topics/{topic_id}/unlock", { params: { path: { topic_id: id } } })),
    onSuccess: (topic) => {
      queryClient.setQueryData(qk.topics.detail(topic.id), topic);
      void queryClient.invalidateQueries({ queryKey: qk.topics.list() });
      void queryClient.invalidateQueries({ queryKey: qk.videos(topic.id) });
    },
  });
}
