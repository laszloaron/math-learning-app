// One question (US-27): the stem through MathMarkdown, then the input for its type. Numeric
// answers are sent as typed: the backend parses `0,5`, `1/2` and the like (test-pipeline.md §5).
import { RadioGroup } from "radix-ui";
import { useId } from "react";

import type { PublicQuestion } from "@/api/types";
import { MathMarkdown } from "@/components/MathMarkdown";
import { Field } from "@/components/ui/Field";
import { Input, Textarea } from "@/components/ui/Input";
import { focusRing } from "@/components/ui/variants";
import { EMPTY_ANSWER, MAX_ANSWER, type DraftAnswer } from "@/features/tests/testRules";
import { cn } from "@/lib/cn";

export function QuestionView({
  question,
  answer = EMPTY_ANSWER,
  onAnswer,
  disabled,
}: {
  question: PublicQuestion;
  answer?: DraftAnswer;
  onAnswer: (answer: DraftAnswer) => void;
  disabled?: boolean;
}) {
  const stemId = useId();
  return (
    <div className="flex flex-col gap-4">
      <div id={stemId}>
        <MathMarkdown variant="chat" text={question.stem} />
      </div>
      {question.type === "multiple_choice" ? (
        <McAnswer
          options={question.options ?? []}
          value={answer.choice_index}
          onChange={(choice_index) => onAnswer({ choice_index, text: "" })}
          labelledBy={stemId}
          disabled={disabled}
        />
      ) : question.type === "numerical" ? (
        <NumericAnswer
          value={answer.text}
          onChange={(text) => onAnswer({ choice_index: null, text })}
          disabled={disabled}
        />
      ) : (
        <TheoryAnswer
          value={answer.text}
          onChange={(text) => onAnswer({ choice_index: null, text })}
          disabled={disabled}
        />
      )}
    </div>
  );
}

export function McAnswer({
  options,
  value,
  onChange,
  labelledBy,
  disabled,
}: {
  options: string[];
  value: number | null;
  onChange: (index: number) => void;
  labelledBy: string;
  disabled?: boolean;
}) {
  return (
    <RadioGroup.Root
      aria-labelledby={labelledBy}
      value={value === null ? "" : String(value)}
      onValueChange={(v) => onChange(Number(v))}
      disabled={disabled}
      className="flex flex-col gap-2"
    >
      {options.map((option, i) => (
        <label
          key={i}
          className={cn(
            "flex cursor-pointer items-start gap-3 rounded-md border border-border p-3",
            "has-[[data-state=checked]]:border-primary has-[[data-state=checked]]:bg-info-soft",
          )}
        >
          <RadioGroup.Item
            value={String(i)}
            className={cn(
              "mt-0.5 grid size-4 shrink-0 place-items-center rounded-full border border-border",
              "data-[state=checked]:border-primary",
              focusRing,
            )}
          >
            <RadioGroup.Indicator className="size-2 rounded-full bg-primary" />
          </RadioGroup.Item>
          <MathMarkdown variant="compact" text={option} className="min-w-0 flex-1" />
        </label>
      ))}
    </RadioGroup.Root>
  );
}

export function NumericAnswer({
  value,
  onChange,
  disabled,
}: {
  value: string;
  onChange: (text: string) => void;
  disabled?: boolean;
}) {
  return (
    <Field label="Your answer" hint="A plain number, e.g. 0.5, 1/2 or -3.">
      <Input
        inputMode="decimal"
        autoComplete="off"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        maxLength={100}
        disabled={disabled}
        className="max-w-48"
      />
    </Field>
  );
}

export function TheoryAnswer({
  value,
  onChange,
  disabled,
}: {
  value: string;
  onChange: (text: string) => void;
  disabled?: boolean;
}) {
  return (
    <Field label="Your answer" counter={{ value: value.length, max: MAX_ANSWER }}>
      <Textarea
        value={value}
        onChange={(e) => onChange(e.target.value)}
        rows={5}
        maxLength={MAX_ANSWER}
        disabled={disabled}
      />
    </Field>
  );
}
