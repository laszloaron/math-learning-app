import { useUiStore } from "@/app/uiStore";
import { useChat } from "@/features/chat/api";

/**
 * F4: the Q&A panel shows for a topic when *Ask* was clicked in this page load or its chat has
 * messages. Closing the chat deletes it, so "the chat exists" and "the panel shows" are one fact.
 */
export function useChatVisible(topicId: number | null): boolean {
  const clicked = useUiStore((s) => topicId !== null && s.askClicked.has(topicId));
  const chat = useChat(topicId);
  return topicId !== null && (clicked || (chat.data?.messages.length ?? 0) > 0);
}
