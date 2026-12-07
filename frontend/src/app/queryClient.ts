// App-wide providers (frontend.md §4). The QueryClient carries the two error rules of §10:
// - queries: a 4xx is an answer (not found, forbidden, …) and is never retried;
// - mutations: a failed mutation shows a toast, unless it is a form mutation (`meta.inline`),
//   which shows the message in its form instead.
import { MutationCache, QueryClient } from "@tanstack/react-query";

import { onUnauthorized } from "@/api/client";
import { ApiError, errorMessage } from "@/api/errors";
import { toast } from "@/components/ui/toastStore";
import { switchSession } from "@/lib/session";

declare module "@tanstack/react-query" {
  interface Register {
    mutationMeta: { inline?: boolean };
  }
}

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        retry: (count, error) =>
          !(error instanceof ApiError && error.status >= 400 && error.status < 500) && count < 2,
        refetchOnWindowFocus: false,
      },
    },
    mutationCache: new MutationCache({
      onError: (error, _variables, _context, mutation) => {
        if (mutation.meta?.inline) return;
        if (error instanceof ApiError && error.status === 401) return; // the guard takes over
        toast({ title: errorMessage(error), tone: "error" });
      },
    }),
  });
}

/**
 * A 401 on any call outside /api/auth/* means the session is gone (expired, logged out in
 * another tab): drop every cached answer and mark nobody logged in. RequireAuth then sends the
 * learner to /login?next=<this page> (frontend.md §10).
 */
export function installSessionHandler(queryClient: QueryClient): void {
  onUnauthorized(() => switchSession(queryClient, null));
}
