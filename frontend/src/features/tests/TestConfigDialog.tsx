// US-26: question types (at least one), mode, difficulty (default Medium), an optional prompt
// and the model. The test always has 5 questions; the backend mixes the chosen types.
import { useState } from "react";

import { errorMessage } from "@/api/errors";
import type { Difficulty, QuestionType, TestMode } from "@/api/types";
import { ConfigForm } from "@/components/ConfigForm";
import { PromptField } from "@/components/PromptField";
import { MAX_PROMPT, promptOrNull } from "@/components/prompt";
import { CheckboxGroup } from "@/components/ui/CheckboxGroup";
import { Dialog } from "@/components/ui/Dialog";
import { Field } from "@/components/ui/Field";
import { SegmentedControl } from "@/components/ui/SegmentedControl";
import { LlmGatedButton, ModelSelect } from "@/features/llm";
import { useCreateTest } from "@/features/tests/api";
import { DIFFICULTIES, MODES, QUESTION_TYPES } from "@/features/tests/testRules";

/** Mounted only while open, so each opening starts from the defaults. */
export function TestConfigDialog({
  topicId,
  onOpenChange,
}: {
  topicId: number;
  onOpenChange: (open: boolean) => void;
}) {
  const create = useCreateTest(topicId);
  const [types, setTypes] = useState<QuestionType[]>([]);
  const [mode, setMode] = useState<TestMode>("practice");
  const [difficulty, setDifficulty] = useState<Difficulty>("medium");
  const [prompt, setPrompt] = useState("");
  const [model, setModel] = useState<string | undefined>(undefined);

  const missing =
    types.length === 0
      ? "Choose at least one question type."
      : !model
        ? "Choose a model."
        : prompt.length > MAX_PROMPT
          ? `The prompt can have at most ${MAX_PROMPT} characters.`
          : null;

  const submit = () => {
    if (missing || !model || create.isPending) return;
    create.mutate(
      { question_types: types, mode, difficulty, user_prompt: promptOrNull(prompt), model },
      { onSuccess: () => onOpenChange(false) },
    );
  };

  return (
    <Dialog
      open
      onOpenChange={onOpenChange}
      title="New test"
      description="5 questions on this topic."
    >
      <ConfigForm
        onSubmit={submit}
        error={create.error ? errorMessage(create.error) : null}
        fields={
          <>
            <Field label="Question types">
              <CheckboxGroup options={QUESTION_TYPES} value={types} onValueChange={setTypes} />
            </Field>
            <Field
              label="Mode"
              hint={
                mode === "practice"
                  ? "Opens on the right; the rest of the app stays usable."
                  : "Opens on its own page; leaving it evaluates it."
              }
            >
              <SegmentedControl options={MODES} value={mode} onValueChange={setMode} />
            </Field>
            <Field label="Difficulty">
              <SegmentedControl
                options={DIFFICULTIES}
                value={difficulty}
                onValueChange={setDifficulty}
              />
            </Field>
            <PromptField
              value={prompt}
              onChange={setPrompt}
              placeholder="e.g. Focus on the geometric interpretation."
            />
          </>
        }
        model={
          <Field label="Model">
            <ModelSelect panel="test" value={model} onValueChange={setModel} />
          </Field>
        }
        submit={
          <LlmGatedButton type="submit" loading={create.isPending} disabledReason={missing}>
            Generate
          </LlmGatedButton>
        }
      />
    </Dialog>
  );
}
