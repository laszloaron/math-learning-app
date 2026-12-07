// The generate / fail / retry pattern (frontend.md §6.2) of topics (US-38), videos (US-24) and
// tests. Presentational: the retry button comes in as a prop (an LlmGatedButton from the
// feature), because components/ can't use the LLM gate.
import type { ReactNode } from "react";

import { Spinner } from "@/components/ui/Spinner";

export function AsyncState({
  status,
  busyText,
  error,
  retry,
  children,
}: {
  status: "busy" | "failed" | "ready";
  busyText: string;
  /** The job's learner message (`error` on the resource). */
  error?: string | null;
  retry?: ReactNode;
  children?: ReactNode;
}) {
  if (status === "busy") {
    return (
      <div className="flex items-center gap-3 py-6 text-text-muted" aria-live="polite">
        <Spinner label={busyText} />
        <p className="text-sm">{busyText}</p>
      </div>
    );
  }
  if (status === "failed") {
    return (
      <div
        role="alert"
        className="flex flex-col items-start gap-3 rounded-md bg-danger-soft p-4 text-sm"
      >
        <p className="text-danger">{error || "Something went wrong."}</p>
        {retry}
      </div>
    );
  }
  return <>{children}</>;
}
