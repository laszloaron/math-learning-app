// Settings, API key and account (frontend.md §5.1, US-43–46).
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, data } from "@/api/client";
import { qk } from "@/lib/queryKeys";
import { switchSession } from "@/lib/session";

export function useSettings() {
  return useQuery({
    queryKey: qk.settings,
    queryFn: async ({ signal }) => data(await api.GET("/api/me/settings", { signal })),
  });
}

/**
 * Save or replace the key (US-43). The backend verifies it first and refuses a rejected key
 * (422 with the reason). The answer is the key info only, so the settings, the models (they
 * depend on the key's provider) and the LLM status are refetched; the status also arrives as an
 * `llm.status` event.
 */
export function useSaveApiKey() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: { provider: string; key: string }) =>
      data(await api.PUT("/api/me/api-key", { body })),
    meta: { inline: true },
    onSuccess: () => invalidateKeyDependents(queryClient),
  });
}

export function useDeleteApiKey() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      await api.DELETE("/api/me/api-key");
    },
    onSuccess: () => invalidateKeyDependents(queryClient),
  });
}

function invalidateKeyDependents(queryClient: ReturnType<typeof useQueryClient>) {
  void queryClient.invalidateQueries({ queryKey: qk.settings });
  void queryClient.invalidateQueries({ queryKey: qk.models });
  void queryClient.invalidateQueries({ queryKey: qk.llmStatus });
}

/** The helper-task models (US-46); `null` means the provider's default. */
export function useUpdateSettings() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: {
      small_tasks_model?: string | null;
      checking_model?: string | null;
    }) => data(await api.PATCH("/api/me/settings", { body })),
    onSuccess: (settings) => queryClient.setQueryData(qk.settings, settings),
  });
}

/** US-45. Afterwards the session is gone: the cache is cleared and nobody is logged in. */
export function useDeleteAccount() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (password: string) => {
      await api.DELETE("/api/me", { body: { password } });
    },
    meta: { inline: true },
    onSuccess: () => switchSession(queryClient, null),
  });
}
