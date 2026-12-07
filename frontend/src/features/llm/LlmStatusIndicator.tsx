// The always-visible LLM status (US-39, architecture.md §5): a dot with its label in the top
// bar. A click opens the hint and *Check again*. While the live connection is down it says
// "Server not reachable" instead (architecture.md §7).
import { Link } from "react-router";

import { errorMessage } from "@/api/errors";
import { paths } from "@/app/paths";
import { Button } from "@/components/ui/Button";
import { buttonVariants } from "@/components/ui/variants";
import { Popover } from "@/components/ui/Popover";
import { StatusDot } from "@/components/ui/Status";
import { useCheckLlmStatus, useLlmStatus } from "@/features/llm/api";
import { FIX_IN_SETTINGS, SERVER_UNREACHABLE, STATUS_VIEW } from "@/features/llm/status";
import { useConnectionState } from "@/lib/events";

export function LlmStatusIndicator() {
  const status = useLlmStatus();
  const check = useCheckLlmStatus();
  const connection = useConnectionState();

  const trigger = (label: string, tone: Parameters<typeof StatusDot>[0]["tone"]) => (
    <button
      type="button"
      className={buttonVariants({ variant: "ghost", size: "sm" })}
      aria-label={`LLM status: ${label}. Show details`}
    >
      <StatusDot tone={tone} label={label} />
    </button>
  );

  if (connection === "reconnecting") {
    return (
      <Popover trigger={trigger(SERVER_UNREACHABLE.label, "error")}>
        <p className="text-sm text-text">{SERVER_UNREACHABLE.hint}</p>
      </Popover>
    );
  }
  if (status.isPending) return trigger("Checking…", "muted");
  if (status.isError) {
    return (
      <Popover trigger={trigger("Status unknown", "muted")}>
        <p className="text-sm text-text">{errorMessage(status.error)}</p>
      </Popover>
    );
  }

  const view = STATUS_VIEW[status.data];
  return (
    <Popover trigger={trigger(view.label, view.tone)}>
      <div className="flex flex-col gap-3">
        <p className="text-sm text-text">{view.hint ?? "Your API key works."}</p>
        {check.isError && (
          <p role="alert" className="text-sm text-danger">
            {errorMessage(check.error)}
          </p>
        )}
        <div className="flex justify-end gap-2">
          {FIX_IN_SETTINGS.has(status.data) && (
            <Link
              to={paths.settings("api-key")}
              className={buttonVariants({ variant: "secondary", size: "sm" })}
            >
              Open settings
            </Link>
          )}
          {status.data !== "no_key" && (
            <Button size="sm" loading={check.isPending} onClick={() => check.mutate()}>
              Check again
            </Button>
          )}
        </div>
      </div>
    </Popover>
  );
}
