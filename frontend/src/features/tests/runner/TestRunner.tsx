// The test in both modes (frontend.md §6.3, US-27): one question at a time, *Previous* /
// *Next*, dots that show which questions are answered, *Evaluate* and *Exit test*. What those
// buttons do comes in through props; the practice panel and the exam page only differ there.
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useState } from "react";

import type { PublicQuestion } from "@/api/types";
import { Button } from "@/components/ui/Button";
import { focusRing } from "@/components/ui/variants";
import { QuestionView } from "@/features/tests/runner/QuestionView";
import { isAnswered, type Draft, type DraftAnswer } from "@/features/tests/testRules";
import type { SaveState } from "@/features/tests/useAnswerDraft";
import { cn } from "@/lib/cn";

const SAVE_TEXT: Record<SaveState, string> = {
  idle: "",
  saving: "Saving…",
  saved: "Saved",
  error: "Not saved. It is retried with your next change.",
};

export function TestRunner({
  questions,
  draft,
  onAnswer,
  saveState,
  onEvaluate,
  onExit,
  evaluating,
  disabled,
}: {
  questions: PublicQuestion[];
  draft: Draft;
  onAnswer: (questionId: number, answer: DraftAnswer) => void;
  saveState: SaveState;
  onEvaluate: () => void;
  onExit: () => void;
  evaluating?: boolean;
  disabled?: boolean;
}) {
  const sorted = [...questions].sort((a, b) => a.position - b.position);
  const [index, setIndex] = useState(0);
  const current = sorted[Math.min(index, sorted.length - 1)];
  if (!current) return null;
  const last = index >= sorted.length - 1;

  return (
    <div className="flex flex-col gap-5">
      <QuestionNav
        count={sorted.length}
        index={index}
        answered={sorted.map((q) => isAnswered(draft[q.id]))}
        onGo={setIndex}
      />
      <h3 className="text-sm font-medium text-text-muted">
        Question {index + 1} of {sorted.length}
      </h3>
      <QuestionView
        key={current.id}
        question={current}
        answer={draft[current.id]}
        onAnswer={(a) => onAnswer(current.id, a)}
        disabled={disabled}
      />
      <div className="flex flex-wrap items-center gap-2 border-t border-border pt-4">
        <Button
          variant="secondary"
          size="sm"
          disabled={index === 0}
          onClick={() => setIndex(index - 1)}
        >
          <ChevronLeft className="size-4" aria-hidden />
          Previous
        </Button>
        {!last && (
          <Button variant="secondary" size="sm" onClick={() => setIndex(index + 1)}>
            Next
            <ChevronRight className="size-4" aria-hidden />
          </Button>
        )}
        {last && (
          // Not gated by the LLM status: the learner must always be able to finish (an exam can't
          // be left open). If grading can't run, the test shows "evaluation failed" + Retry.
          <Button size="sm" loading={evaluating} disabled={disabled} onClick={onEvaluate}>
            Evaluate
          </Button>
        )}
        <Button variant="ghost" size="sm" className="ml-auto" disabled={disabled} onClick={onExit}>
          Exit test
        </Button>
      </div>
      <p className="min-h-4 text-xs text-text-muted" aria-live="polite">
        {SAVE_TEXT[saveState]}
      </p>
    </div>
  );
}

/** The question dots: filled when answered; the current one is ringed. */
export function QuestionNav({
  count,
  index,
  answered,
  onGo,
}: {
  count: number;
  index: number;
  answered: boolean[];
  onGo: (index: number) => void;
}) {
  return (
    <nav aria-label="Questions" className="flex gap-2">
      {Array.from({ length: count }, (_, i) => (
        <button
          key={i}
          type="button"
          onClick={() => onGo(i)}
          aria-current={i === index ? "step" : undefined}
          aria-label={`Question ${i + 1}${answered[i] ? ", answered" : ", not answered"}`}
          className={cn(
            "grid size-7 place-items-center rounded-full border text-xs",
            answered[i]
              ? "border-primary bg-primary text-on-primary"
              : "border-border bg-surface text-text-muted",
            i === index && "ring-2 ring-primary ring-offset-2 ring-offset-surface",
            focusRing,
          )}
        >
          {i + 1}
        </button>
      ))}
    </nav>
  );
}
