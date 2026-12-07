// Whether an LLM call may be started now (frontend.md §5.2, US-39): only while the status is
// `connected` and the live connection to the server is open. Every button that starts a
// generation or sends a question uses it, through LlmGatedButton.
import { useLlmStatus } from "@/features/llm/api";
import { SERVER_UNREACHABLE, STATUS_VIEW } from "@/features/llm/status";
import { useConnectionState } from "@/lib/events";

export interface LlmGate {
  enabled: boolean;
  /** Why it is disabled; null when enabled. */
  hint: string | null;
}

export function useLlmGate(): LlmGate {
  const status = useLlmStatus();
  const connection = useConnectionState();
  if (connection === "reconnecting") return { enabled: false, hint: SERVER_UNREACHABLE.hint };
  if (status.isPending) return { enabled: false, hint: "Checking your LLM access…" };
  if (status.isError) return { enabled: false, hint: "Your LLM access could not be checked." };
  const view = STATUS_VIEW[status.data];
  return status.data === "connected"
    ? { enabled: true, hint: null }
    : { enabled: false, hint: view.hint };
}
