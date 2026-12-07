// Catches render errors per route (frontend.md §10), so one broken page doesn't blank the app.
import { isRouteErrorResponse, Link, useRouteError } from "react-router";

import { paths } from "@/app/paths";
import { buttonVariants } from "@/components/ui/variants";

export function RouteError() {
  const error = useRouteError();
  const notFound = isRouteErrorResponse(error) && error.status === 404;
  return (
    <div role="alert" className="grid min-h-[50vh] place-items-center p-6">
      <div className="flex max-w-md flex-col items-center gap-3 text-center">
        <p className="font-medium text-text">
          {notFound ? "This page doesn't exist." : "This page could not be shown."}
        </p>
        {!notFound && (
          <p className="text-sm text-text-muted">
            Reload the page. If it happens again, open another topic.
          </p>
        )}
        <Link to={paths.home()} className={buttonVariants({ variant: "secondary" })}>
          Go to the start page
        </Link>
      </div>
    </div>
  );
}
