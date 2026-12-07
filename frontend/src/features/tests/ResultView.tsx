// The result of an evaluated test (US-30, US-31): the score, and per question the stem, the
// learner's answer, the correct answer and correct/wrong (with words, not colour alone). No
// written explanation by default; *Explain* sends one to the Q&A panel.
import { Check, X } from "lucide-react";

import type { ResultItem, TestResult } from "@/api/types";
import { useUiStore } from "@/app/uiStore";
import { MathMarkdown } from "@/components/MathMarkdown";
import { useChatBusy } from "@/features/chat";
import { LlmGatedButton, useDefaultModel } from "@/features/llm";
import { useExplainQuestion } from "@/features/tests/api";
import { testLabel } from "@/features/tests/testRules";

export function ResultView({ result }: { result: TestResult }) {
  const items = [...result.items].sort((a, b) => a.position - b.position);
  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-col gap-1">
        <p className="text-sm text-text-muted">
          {testLabel({
            mode: result.mode,
            difficulty: result.difficulty,
            created_at: result.evaluated_at ?? new Date().toISOString(),
          })}
        </p>
        <h1 className="text-2xl font-semibold">
          Score: {result.score} / {items.length}
        </h1>
      </header>
      <ol className="flex flex-col gap-4">
        {items.map((item, i) => (
          <li key={item.question_id}>
            <ResultQuestion item={item} number={i + 1} topicId={result.topic_id} />
          </li>
        ))}
      </ol>
    </div>
  );
}

export function ResultQuestion({
  item,
  number,
  topicId,
}: {
  item: ResultItem;
  number: number;
  topicId: number;
}) {
  const explain = useExplainQuestion(topicId);
  const chatBusy = useChatBusy(topicId);
  const model = useDefaultModel("chat");
  const markAsk = useUiStore((s) => s.markAsk);
  const setRightPanelOpen = useUiStore((s) => s.setRightPanelOpen);

  const reason = chatBusy
    ? "Finish the open question in the Q&A panel first."
    : !model
      ? "No model available for the Q&A."
      : null;

  return (
    <article className="flex flex-col gap-3 rounded-lg border border-border bg-surface p-4">
      <header className="flex items-center justify-between gap-3">
        <h2 className="text-sm font-medium text-text-muted">Question {number}</h2>
        {item.is_correct ? (
          <span className="inline-flex items-center gap-1 text-sm font-medium text-success">
            <Check className="size-4" aria-hidden /> Correct
          </span>
        ) : (
          <span className="inline-flex items-center gap-1 text-sm font-medium text-danger">
            <X className="size-4" aria-hidden /> Wrong
          </span>
        )}
      </header>
      <MathMarkdown variant="chat" text={item.stem} />
      <dl className="grid gap-2 text-sm sm:grid-cols-[8rem_1fr]">
        <dt className="text-text-muted">Your answer</dt>
        <dd>
          {item.answer.trim() ? (
            <MathMarkdown variant="compact" text={item.answer} />
          ) : (
            <span className="text-text-muted italic">Not answered</span>
          )}
        </dd>
        <dt className="text-text-muted">Correct answer</dt>
        <dd>
          <MathMarkdown variant="compact" text={item.correct_answer} />
        </dd>
      </dl>
      <LlmGatedButton
        variant="secondary"
        size="sm"
        className="self-start"
        disabledReason={reason}
        loading={explain.isPending}
        onClick={() =>
          model &&
          explain.mutate(
            { questionId: item.question_id, model },
            {
              onSuccess: () => {
                markAsk(topicId);
                setRightPanelOpen(true); // the sheet below 1024 px
              },
            },
          )
        }
      >
        Explain
      </LlmGatedButton>
    </article>
  );
}
