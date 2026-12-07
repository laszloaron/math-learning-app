// LLM status and models (frontend.md §5.1, architecture.md §5). The status is loaded once; then
// the SSE stream writes it (`llm.status`), so it never goes stale by itself.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, data } from "@/api/client";
import type { LlmStatus } from "@/api/types";
import { qk } from "@/lib/queryKeys";

export function useLlmStatus() {
  return useQuery({
    queryKey: qk.llmStatus,
    queryFn: async ({ signal }): Promise<LlmStatus> =>
      data(await api.GET("/api/llm/status", { signal })).status,
    staleTime: Infinity,
  });
}

/** *Check again* (US-39): the backend re-checks the key at once and answers the new status. */
export function useCheckLlmStatus() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async () => data(await api.POST("/api/llm/status/check")).status,
    onSuccess: (status) => queryClient.setQueryData(qk.llmStatus, status),
  });
}

/** The catalog models the learner's key can use. Listing them checks the key, so only with one. */
export function useModels(enabled = true) {
  return useQuery({
    queryKey: qk.models,
    queryFn: async ({ signal }) => data(await api.GET("/api/models", { signal })),
    staleTime: 5 * 60_000,
    enabled,
  });
}
