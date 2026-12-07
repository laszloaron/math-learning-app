// /login and /register are for visitors only (frontend.md §2, footnote 1). The guard also owns
// where a learner goes once logged in: a successful login or registration updates the `me` query,
// and this guard then redirects. One place decides, so the form and the guard can't race:
// - /login → `?next=` (only a path inside the app, `safeNext`), else /;
// - /register → /settings#api-key (US-40 → US-43): the new learner adds their key first.
// A server error falls through to the form, which shows it on submit.
import { Navigate, Outlet, useSearchParams } from "react-router";

import { safeNext } from "@/app/paths";
import { FullPageSpinner } from "@/app/guards/RequireAuth";
import { useMe } from "@/features/auth";

export function PublicOnly({ redirectTo }: { redirectTo?: string }) {
  const me = useMe();
  const [search] = useSearchParams();
  if (me.isPending) return <FullPageSpinner />;
  if (me.data) return <Navigate to={redirectTo ?? safeNext(search.get("next"))} replace />;
  return <Outlet />;
}
