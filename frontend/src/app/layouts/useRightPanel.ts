import { useParams } from "react-router";

import { useUiStore } from "@/app/uiStore";
import { useChatVisible } from "@/features/chat";

/** The topic whose Q&A may show: the one in the URL (topic page or one of its test results). */
export function useUrlTopicId(): number | null {
  const id = Number(useParams().topicId);
  return Number.isInteger(id) && id > 0 ? id : null;
}

/** Whether the right column has anything to show: a pinned practice test or the Q&A. */
export function useRightPanelVisible(): boolean {
  const chat = useChatVisible(useUrlTopicId());
  const practice = useUiStore((s) => s.practiceTest !== null);
  return chat || practice;
}
