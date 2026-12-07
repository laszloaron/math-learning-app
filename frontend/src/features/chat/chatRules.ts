// Pure rules of the Q&A panel, kept out of the component files (fast refresh).
import type { ChatMessage } from "@/api/types";

/** The learner's last message (a question or an Explain request), if any. */
export function lastLearnerMessage(messages: ChatMessage[]): ChatMessage | null {
  return [...messages].reverse().find((m) => m.role === "user") ?? null;
}

/**
 * Why a new question can't be sent now, or null. The backend refuses a second question while
 * one is in flight (409); the panel says why before the learner tries.
 */
export function askBlockedReason(messages: ChatMessage[]): string | null {
  const last = lastLearnerMessage(messages);
  if (last?.status === "pending") return "Wait for the answer to your last question.";
  if (last?.status === "waiting") return "Choose a topic above or click Continue first.";
  return null;
}

/** US-33: prompts offered while the chat is empty. A click puts the text in the composer. */
export const SUGGESTED_PROMPTS = [
  "Summarize this topic in one page.",
  "Give me another worked example.",
  "What are the most common mistakes with this?",
  "How is this used in machine learning?",
] as const;
