import { useChat } from "@/features/chat/api";
import { askBlockedReason } from "@/features/chat/chatRules";

/**
 * Whether the topic's Q&A still has a question in flight (pending, or waiting for *Continue*).
 * *Explain* (US-31) is disabled then, as a new question would be (the backend answers 409).
 */
export function useChatBusy(topicId: number): boolean {
  const chat = useChat(topicId);
  return askBlockedReason(chat.data?.messages ?? []) !== null;
}
