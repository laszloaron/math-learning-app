// Topic data hooks (frontend.md §5.1, Epics 1–4). Mutations write the returned resource or
// invalidate; the SSE events refetch again when a background job changes something.
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, data } from "@/api/client";
import type { DetailLevel, TopicDetail } from "@/api/types";
import { qk } from "@/lib/queryKeys";

export function useTopics() {
  return useQuery({
    queryKey: qk.topics.list(),
    queryFn: async ({ signal }) => data(await api.GET("/api/topics", { signal })),
  });
}

export function useTopic(id: number) {
  return useQuery({
    queryKey: qk.topics.detail(id),
    queryFn: async ({ signal }) =>
      data(await api.GET("/api/topics/{topic_id}", { params: { path: { topic_id: id } }, signal })),
    enabled: Number.isInteger(id) && id > 0,
    placeholderData: keepPreviousData,
  });
}

/**
 * Topic ideas (US-08). An LLM call on the learner's key, so it runs once per page load and only
 * while the LLM is connected, not on every visit to /topics/new (frontend.md §5.1).
 */
export function useSuggestions(enabled: boolean) {
  return useQuery({
    queryKey: qk.topics.suggestions,
    queryFn: async ({ signal }) =>
      data(await api.GET("/api/topics/suggestions", { signal })).topics,
    enabled,
    staleTime: Infinity,
    retry: false,
  });
}

export function useDeleteImpact(id: number, enabled: boolean) {
  return useQuery({
    queryKey: qk.topics.deleteImpact(id),
    queryFn: async ({ signal }) =>
      data(
        await api.GET("/api/topics/{topic_id}/delete-impact", {
          params: { path: { topic_id: id } },
          signal,
        }),
      ),
    enabled,
    staleTime: 0,
  });
}

export interface CreateTopicInput {
  topic: string;
  detail_level: DetailLevel;
  user_prompt: string | null;
  model: string;
  from_prerequisite_id: number | null;
  from_chat_concept_id: number | null;
  video: { prompt: string | null; model: string } | null;
}

/**
 * Stage 0 (the topic check) runs inside this call: a vague topic answers 422
 * `needs_clarification` with a question and suggestions (US-09), and nothing is created.
 */
export function useCreateTopic() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: CreateTopicInput) => data(await api.POST("/api/topics", { body })),
    meta: { inline: true },
    onSuccess: (topic) => {
      queryClient.setQueryData(qk.topics.detail(topic.id), topic);
      // The list, and the topic whose prerequisite or chat concept it came from (now a link).
      void queryClient.invalidateQueries({ queryKey: qk.topics.all });
      // The backend remembered the models as the learner's last choices (`last_models`).
      void queryClient.invalidateQueries({ queryKey: qk.settings });
    },
  });
}

function useTopicMutation<V>(call: (id: number, vars: V) => Promise<TopicDetail>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...vars }: { id: number } & V) => call(id, vars as V),
    onSuccess: (topic) => {
      queryClient.setQueryData(qk.topics.detail(topic.id), topic);
      void queryClient.invalidateQueries({ queryKey: qk.topics.list() });
    },
  });
}

export function useRenameTopic() {
  return useTopicMutation<{ title: string }>(async (id, { title }) =>
    data(
      await api.PATCH("/api/topics/{topic_id}", {
        params: { path: { topic_id: id } },
        body: { title },
      }),
    ),
  );
}

/** US-38: continues the failed generation. */
export function useRetryTopic() {
  return useTopicMutation<object>(async (id) =>
    data(await api.POST("/api/topics/{topic_id}/retry", { params: { path: { topic_id: id } } })),
  );
}

/** US-06. Everything cached under the topic goes with it. */
export function useDeleteTopic() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: number) => {
      await api.DELETE("/api/topics/{topic_id}", { params: { path: { topic_id: id } } });
      return id;
    },
    meta: { inline: true },
    onSuccess: (id) => {
      queryClient.removeQueries({ queryKey: qk.topics.detail(id) });
      // Topics that linked to it now show "The linked topic was deleted." (US-42).
      void queryClient.invalidateQueries({ queryKey: qk.topics.all });
    },
  });
}
