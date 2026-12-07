// The Q&A panel of one topic (frontend.md F4, §6.3 `chat/`, US-32–US-37). It follows the topic
// in the URL; the model choice and the draft are local, so the parent keys it on the topic.
import { MessageCircleQuestion, X } from "lucide-react";
import { useRef, useState, type KeyboardEvent } from "react";

import { errorMessage } from "@/api/errors";
import type { IdTitle } from "@/api/types";
import { useUiStore } from "@/app/uiStore";
import { MAX_PROMPT } from "@/components/prompt";
import { Button } from "@/components/ui/Button";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { IconButton } from "@/components/ui/IconButton";
import { Textarea } from "@/components/ui/Input";
import { Panel } from "@/components/ui/Panel";
import { Spinner } from "@/components/ui/Spinner";
import { Tooltip } from "@/components/ui/Tooltip";
import { focusRing } from "@/components/ui/variants";
import { LlmGatedButton, ModelSelect } from "@/features/llm";
import { useAsk, useChat, useCloseChat } from "@/features/chat/api";
import { askBlockedReason, SUGGESTED_PROMPTS } from "@/features/chat/chatRules";
import { MessageList } from "@/features/chat/MessageList";
import { cn } from "@/lib/cn";

export function ChatPanel({ topic, className }: { topic: IdTitle; className?: string }) {
  const chat = useChat(topic.id);
  const collapsed = useUiStore((s) => s.collapsed.chat);
  const setCollapsed = useUiStore((s) => s.setCollapsed);
  const clearAsk = useUiStore((s) => s.clearAsk);
  const close = useCloseChat(topic.id);
  const [confirming, setConfirming] = useState(false);
  const [draft, setDraft] = useState("");
  const [model, setModel] = useState<string | undefined>(undefined);
  const composer = useRef<HTMLTextAreaElement>(null);

  const messages = chat.data?.messages ?? [];
  // US-34: closing deletes the session, so it asks first; an empty chat has nothing to lose.
  const onClose = () => (messages.length > 0 ? setConfirming(true) : clearAsk(topic.id));

  return (
    <Panel
      title={`Questions · ${topic.title}`}
      className={className}
      bodyClassName="flex flex-col overflow-y-hidden p-0"
      collapsed={collapsed}
      onCollapsedChange={(c) => setCollapsed("chat", c)}
      actions={
        <IconButton label="Close the Q&A" onClick={onClose}>
          <X className="size-4" aria-hidden />
        </IconButton>
      }
    >
      {chat.isPending ? (
        <div className="flex flex-1 items-center justify-center">
          <Spinner label="Loading the Q&A" />
        </div>
      ) : chat.isError ? (
        <div className="flex flex-1 flex-col items-center justify-center gap-2 p-4 text-sm">
          <p className="text-danger">{errorMessage(chat.error)}</p>
          <Button variant="secondary" size="sm" onClick={() => void chat.refetch()}>
            Try again
          </Button>
        </div>
      ) : messages.length === 0 ? (
        <SuggestedPrompts
          onPick={(text) => {
            setDraft(text);
            composer.current?.focus();
          }}
        />
      ) : (
        <MessageList topic={topic} messages={messages} />
      )}
      <ChatComposer
        topicId={topic.id}
        inputRef={composer}
        draft={draft}
        onDraftChange={setDraft}
        model={model}
        onModelChange={setModel}
        blockedReason={chat.data ? askBlockedReason(messages) : "Loading the Q&A…"}
      />
      <ConfirmDialog
        open={confirming}
        onOpenChange={setConfirming}
        title="Close the Q&A?"
        description="Closing deletes this topic's questions and answers. This can't be undone."
        confirmLabel="Close and delete"
        tone="danger"
        onConfirm={async () => {
          await close.mutateAsync();
          clearAsk(topic.id);
        }}
      />
    </Panel>
  );
}

/** US-33: offered while the chat is empty; a click fills the composer, it doesn't send. */
function SuggestedPrompts({ onPick }: { onPick: (text: string) => void }) {
  return (
    <div className="flex flex-1 flex-col gap-3 overflow-y-auto p-4">
      <p className="flex items-center gap-2 text-sm text-text-muted">
        <MessageCircleQuestion className="size-4" aria-hidden />
        Ask anything about this topic.
      </p>
      <ul className="flex flex-col gap-2">
        {SUGGESTED_PROMPTS.map((text) => (
          <li key={text}>
            <button
              type="button"
              onClick={() => onPick(text)}
              className={cn(
                "w-full rounded-md border border-border px-3 py-2 text-left text-sm hover:bg-surface-muted",
                focusRing,
              )}
            >
              {text}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

/**
 * Enter sends, Shift+Enter is a new line. Typing stays possible while an answer is pending;
 * only sending waits (the backend allows one question in flight).
 */
export function ChatComposer({
  topicId,
  inputRef,
  draft,
  onDraftChange,
  model,
  onModelChange,
  blockedReason,
}: {
  topicId: number;
  inputRef?: React.Ref<HTMLTextAreaElement>;
  draft: string;
  onDraftChange: (text: string) => void;
  model: string | undefined;
  onModelChange: (model: string) => void;
  blockedReason: string | null;
}) {
  const ask = useAsk(topicId);
  const text = draft.trim();
  const reason =
    blockedReason ??
    (!text
      ? "Type a question."
      : text.length > MAX_PROMPT
        ? `At most ${MAX_PROMPT} characters.`
        : !model
          ? "Choose a model."
          : null);

  const send = () => {
    if (reason || !model || ask.isPending) return;
    ask.mutate({ text, model }, { onSuccess: () => onDraftChange("") });
  };
  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      send();
    }
  };

  return (
    <form
      className="flex flex-col gap-2 border-t border-border p-3"
      onSubmit={(e) => {
        e.preventDefault();
        send();
      }}
    >
      <Textarea
        ref={inputRef}
        aria-label="Your question"
        placeholder="Ask about this topic…"
        value={draft}
        onChange={(e) => onDraftChange(e.target.value)}
        onKeyDown={onKeyDown}
        rows={2}
        maxRows={8}
        invalid={draft.length > MAX_PROMPT}
      />
      <div className="flex items-center gap-2">
        <div className="min-w-0 flex-1">
          <ModelSelect
            panel="chat"
            aria-label="Model for the answers"
            value={model}
            onValueChange={onModelChange}
          />
        </div>
        <LlmGatedButton type="submit" size="sm" loading={ask.isPending} disabledReason={reason}>
          Send
        </LlmGatedButton>
      </div>
    </form>
  );
}

/**
 * *Ask* in the topic header (US-32). Opening the panel is not an LLM call, so it is not gated by
 * the LLM status, only by the unlock rule (the backend refuses questions before it, 409).
 */
export function AskButton({ topicId, unlocked }: { topicId: number; unlocked: boolean }) {
  const markAsk = useUiStore((s) => s.markAsk);
  const setRightPanelOpen = useUiStore((s) => s.setRightPanelOpen);
  return (
    <Tooltip content={unlocked ? null : "Read the explanation first."}>
      <Button
        variant="secondary"
        size="sm"
        disabled={!unlocked}
        onClick={() => {
          markAsk(topicId);
          setRightPanelOpen(true); // the sheet below 1024 px
        }}
      >
        <MessageCircleQuestion className="size-4" aria-hidden />
        Ask
      </Button>
    </Tooltip>
  );
}
