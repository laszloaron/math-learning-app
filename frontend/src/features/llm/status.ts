// What each LLM status looks like and what the learner can do about it (architecture.md §5
// "LLM status", US-39). Typed against the generated `LLMStatus` union: a new backend status
// fails the type check here until it has a label and a hint.
import type { LlmStatus } from "@/api/types";
import type { Tone } from "@/components/ui/Status";

export const STATUS_VIEW: Record<LlmStatus, { label: string; tone: Tone; hint: string | null }> = {
  connected: { label: "Connected", tone: "ok", hint: null },
  no_key: { label: "No API key", tone: "muted", hint: "Add your API key in the settings." },
  key_invalid: {
    label: "Key rejected",
    tone: "error",
    hint: "Your API key was rejected. Check it in the settings.",
  },
  quota_exceeded: {
    label: "No credit left",
    tone: "error",
    hint: "Your OpenAI account has no credit left. Add credit or raise the project's limit.",
  },
  rate_limited: {
    label: "Rate-limited",
    tone: "warn",
    hint: "The provider is rate-limiting your key. Try again in a minute.",
  },
  provider_unreachable: {
    label: "Provider not reachable",
    tone: "warn",
    hint: "The LLM provider can't be reached right now. Try again later.",
  },
};

/** Statuses the learner fixes in the settings (the hint links there). */
export const FIX_IN_SETTINGS: ReadonlySet<LlmStatus> = new Set(["no_key", "key_invalid"]);

export const SERVER_UNREACHABLE = {
  label: "Server not reachable",
  hint: "The app can't reach its server. It reconnects by itself.",
};
