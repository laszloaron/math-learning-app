// Only a logged-in learner gets past this route (US-01: "nothing else of the app is
// reachable"). Nobody logged in → /login?next=<this page>. The SSE stream lives here, so it is
// open exactly while someone is logged in.
import { Navigate, Outlet, useLocation } from "react-router";

import { errorMessage } from "@/api/errors";
import { EventStream } from "@/app/EventStream";
import { paths } from "@/app/paths";
import { Button } from "@/components/ui/Button";
import { Spinner } from "@/components/ui/Spinner";
import { useMe } from "@/features/auth";

export function RequireAuth() {
  const me = useMe();
  const location = useLocation();

  if (me.isPending) return <FullPageSpinner />;
  if (me.isError) {
    return (
      <div className="grid min-h-screen place-items-center bg-bg p-6">
        <div className="flex flex-col items-center gap-3 text-center">
          <p className="text-sm text-text">{errorMessage(me.error)}</p>
          <Button variant="secondary" onClick={() => void me.refetch()}>
            Try again
          </Button>
        </div>
      </div>
    );
  }
  if (me.data === null) {
    const next = location.pathname + location.search + location.hash;
    return <Navigate to={paths.login(next === "/" ? undefined : next)} replace />;
  }
  return (
    <>
      <EventStream />
      <Outlet />
    </>
  );
}

export function FullPageSpinner() {
  return (
    <div className="grid min-h-screen place-items-center bg-bg text-text-muted">
      <Spinner size="lg" />
    </div>
  );
}
