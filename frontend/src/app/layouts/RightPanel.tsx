// The right column (frontend.md §3, F1, F4): the pinned practice test on top and the Q&A panel
// of the topic in the URL below, split 50/50 when both show. The column exists only while one
// of them shows (useRightPanelVisible).
import { useUrlTopicId } from "@/app/layouts/useRightPanel";
import { useUiStore } from "@/app/uiStore";
import { ChatPanel, useChatVisible } from "@/features/chat";
import { PracticeTestPanel } from "@/features/tests";
import { useTopic } from "@/features/topics";

export function RightPanel() {
  const topicId = useUrlTopicId();
  const chatVisible = useChatVisible(topicId);
  const topic = useTopic(topicId ?? 0);
  const practice = useUiStore((s) => s.practiceTest);
  const showChat = topicId !== null && chatVisible && topic.data?.id === topicId;

  return (
    <div className="flex h-full min-h-0 flex-col gap-3 p-3">
      {practice && (
        <PracticeTestPanel
          key={practice.testId}
          testId={practice.testId}
          topicId={practice.topicId}
          className="min-h-0 flex-1"
        />
      )}
      {showChat && topic.data && (
        <ChatPanel
          key={topicId}
          topic={{ id: topic.data.id, title: topic.data.title }}
          className="min-h-0 flex-1"
        />
      )}
    </div>
  );
}
