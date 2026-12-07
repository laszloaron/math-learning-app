// Auth data hooks (frontend.md §5.1). Login, register and logout drop the whole query cache
// (`switchSession`): one learner's data must never show for the next on the same browser (US-01).
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, data } from "@/api/client";
import { isApiError } from "@/api/errors";
import type { Me } from "@/api/types";
import { qk } from "@/lib/queryKeys";
import { switchSession } from "@/lib/session";

/** The logged-in learner; `null` when nobody is (a 401 is an answer here, not an error). */
export function useMe() {
  return useQuery({
    queryKey: qk.me,
    queryFn: async ({ signal }): Promise<Me | null> => {
      try {
        return data(await api.GET("/api/auth/me", { signal }));
      } catch (error) {
        if (isApiError(error) && error.status === 401) return null;
        throw error;
      }
    },
    staleTime: Infinity,
  });
}

export function useLogin() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: { username: string; password: string }) =>
      data(await api.POST("/api/auth/login", { body })),
    meta: { inline: true },
    onSuccess: (me) => switchSession(queryClient, me),
  });
}

export function useRegister() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: { invite_code: string; username: string; password: string }) =>
      data(await api.POST("/api/auth/register", { body })),
    meta: { inline: true },
    onSuccess: (me) => switchSession(queryClient, me),
  });
}

export function useLogout() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      await api.POST("/api/auth/logout");
    },
    // Also when the call fails (e.g. the session had already expired): locally logged out.
    onSettled: () => switchSession(queryClient, null),
  });
}

export function useInvite(code: string) {
  return useQuery({
    queryKey: qk.invite(code),
    queryFn: async ({ signal }) =>
      data(await api.GET("/api/auth/invites/{code}", { params: { path: { code } }, signal })),
    enabled: code !== "",
    staleTime: Infinity,
  });
}
