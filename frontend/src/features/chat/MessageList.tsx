// The messages of one Q&A session (frontend.md §6.3 `chat/`). Learner text is shown as plain
// text; only the model's answers go through MathMarkdown. Held answers never arrive here (the
// backend drops them), so the client has nothing to hide.
import { useLayoutEffect, useRef, type ReactNode } from "react";

import type { ChatMessage, IdTitle } from "@/api/types";
import { paths } from "@/app/paths";
import { ChipButton } from "@/components/ChipButton";
import { MathMarkdown } from "@/components/MathMarkdown";
import { Button } from "@/components/ui/Button";
import { Spinner } from "@/components/ui/Spinner";
import { LlmGatedButton } from "@/features/llm";
import { useContinue, useRetryQuestion } from "@/features/chat/api";
import { lastLearnerMessage } from "@/features/chat/chatRules";
import { useNavigateWithTrail } from "@/lib/trail";

/** Within this many pixels of the bottom the list follows new messages. */
const STICK_PX = 48;

/** Scrolls to new messages unless the learner scrolled up to read. */
export function MessageList({ topic, messages }: { topic: IdTitle; messages: ChatMessage[] }) {
  const ref = useRef<HTMLDivElement>(null);
  const stick = useRef(true);
  const last = lastLearnerMessage(messages);

  useLayoutEffect(() => {
    const el = ref.current;
    if (el && stick.current) el.scrollTop = el.scrollHeight;
  }, [messages]);

  return (
    <div
      ref={ref}
      onScroll={(e) => {
        const el = e.currentTarget;
        stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < STICK_PX;
      }}
      className="min-h-0 flex-1 overflow-y-auto p-4"
      aria-live="polite"
    >
      <ol className="flex flex-col gap-3">
        {messages.map((m) => (
          <li key={m.id}>
            <MessageItem
              topic={topic}
              message={m}
              messages={messages}
              isLastQuestion={m.id === last?.id}
            />
          </li>
        ))}
      </ol>
    </div>
  );
}

export function MessageItem({
  topic,
  message: m,
  messages,
  isLastQuestion,
}: {
  topic: IdTitle;
  message: ChatMessage;
  messages: ChatMessage[];
  isLastQuestion: boolean;
}) {
  switch (m.kind) {
    case "question":
    case "explain_request":
      return (
        <div className="flex flex-col items-end gap-1.5">
          <Bubble mine>{m.text}</Bubble>
          {m.status === "pending" && <Pending />}
          {m.status === "failed" && (
            <Failed topicId={topic.id} message={m} canRetry={isLastQuestion} />
          )}
        </div>
      );
    case "answer":
      return (
        <Bubble>
          <MathMarkdown variant="chat" text={m.text} />
        </Bubble>
      );
    case "concept_check": {
      const question = messages.find((q) => q.id === m.reply_to_id);
      return <ConceptCheck topic={topic} message={m} waiting={question?.status === "waiting"} />;
    }
  }
}

function Bubble({ mine = false, children }: { mine?: boolean; children: ReactNode }) {
  return (
    <div
      className={
        mine
          ? "max-w-[85%] rounded-lg bg-primary px-3 py-2 text-sm whitespace-pre-wrap text-on-primary"
          : "max-w-full rounded-lg bg-surface-muted px-3 py-2"
      }
    >
      {children}
    </div>
  );
}

function Pending() {
  return (
    <div className="flex items-center gap-2 self-start text-sm text-text-muted">
      <Spinner size="sm" label="Answering" />
      Answering…
    </div>
  );
}

function Failed({
  topicId,
  message,
  canRetry,
}: {
  topicId: number;
  message: ChatMessage;
  canRetry: boolean;
}) {
  const retry = useRetryQuestion(topicId);
  return (
    <div
      role="alert"
      className="flex flex-col items-start gap-2 self-stretch rounded-md bg-danger-soft p-3 text-sm"
    >
      <p className="text-danger">{message.error || "The answer could not be generated."}</p>
      {canRetry && (
        <LlmGatedButton
          variant="secondary"
          size="sm"
          loading={retry.isPending}
          onClick={() => retry.mutate(message.id)}
        >
          Retry
        </LlmGatedButton>
      )}
    </div>
  );
}

/**
 * US-35/36/37: before the answer, the topics it builds on that the learner may not know. A click
 * opens the new topic config prefilled (the question waits); once the learner starts it, that
 * concept is no longer clickable. *Continue* shows the answer and skips these concepts later.
 */
export function ConceptCheck({
  topic,
  message,
  waiting,
}: {
  topic: IdTitle;
  message: ChatMessage;
  waiting: boolean;
}) {
  const navigateWithTrail = useNavigateWithTrail();
  const cont = useContinue(topic.id);
  return (
    <div className="flex flex-col gap-3 rounded-lg border border-border p-3">
      <MathMarkdown variant="compact" text={message.text} />
      <ul className="flex flex-wrap gap-2">
        {message.concepts.map((c) => (
          <li key={c.id}>
            {c.started_topic_id !== null || !waiting ? (
              <ChipButton
                state="disabled"
                title={c.started_topic_id !== null ? "Started as a topic" : undefined}
              >
                {c.title}
              </ChipButton>
            ) : (
              <ChipButton
                state="action"
                onClick={() =>
                  navigateWithTrail(paths.newTopic({ title: c.title, fromConcept: c.id }), topic)
                }
              >
                {c.title}
              </ChipButton>
            )}
          </li>
        ))}
      </ul>
      {waiting && (
        <Button
          size="sm"
          className="self-start"
          loading={cont.isPending}
          onClick={() => message.reply_to_id !== null && cont.mutate(message.reply_to_id)}
        >
          Continue
        </Button>
      )}
    </div>
  );
}
