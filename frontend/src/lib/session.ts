// Switching the logged-in learner (login, register, logout, account deleted, session expired).
// One learner's cached data must never show for the next on the same browser (US-01), so every
// cached answer is dropped. `me` itself is kept and overwritten instead of removed: the guards
// observe it, and an observer of a removed query would not see the new value, so the redirect
// to or from /login would not happen.
import type { QueryClient } from "@tanstack/react-query";

import type { Me } from "@/api/types";
import { qk } from "@/lib/queryKeys";

export function switchSession(queryClient: QueryClient, me: Me | null): void {
  void queryClient.cancelQueries({ predicate: (q) => q.queryKey[0] !== qk.me[0] });
  queryClient.removeQueries({ predicate: (q) => q.queryKey[0] !== qk.me[0] });
  queryClient.setQueryData(qk.me, me);
}
