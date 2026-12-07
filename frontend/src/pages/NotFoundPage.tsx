import { Link } from "react-router";

import { paths } from "@/app/paths";
import { buttonVariants } from "@/components/ui/variants";
import { useDocumentTitle } from "@/lib/hooks/useDocumentTitle";

export function NotFoundPage() {
  useDocumentTitle("Page not found");
  return (
    <div className="flex flex-col items-center gap-4 text-center">
      <h1 className="text-base font-semibold">Page not found</h1>
      <p className="text-sm text-text-muted">The address doesn't lead anywhere in this app.</p>
      <Link to={paths.home()} className={buttonVariants({ variant: "secondary" })}>
        Go to the start page
      </Link>
    </div>
  );
}
