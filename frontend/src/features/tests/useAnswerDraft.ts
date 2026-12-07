// The answers of the open test (frontend.md §5.2). Initialised from the server once; then this
// is the only source while the test is open, so no refetch can overwrite typing. Each change
// saves the full answer set 800 ms later (`PUT /answers`); a pending save runs on unmount.
import { useCallback, useEffect, useRef, useState } from "react";

import type { AnswerIn, TestForTaking } from "@/api/types";
import { saveAnswers } from "@/features/tests/api";
import {
  draftFromSaved,
  toAnswersIn,
  type Draft,
  type DraftAnswer,
} from "@/features/tests/testRules";
import { useDebouncedCallback } from "@/lib/hooks/useDebouncedCallback";

export const SAVE_DELAY_MS = 800;

export type SaveState = "idle" | "saving" | "saved" | "error";

export function useAnswerDraft(test: TestForTaking | undefined) {
  const [draft, setDraft] = useState<Draft | null>(null);
  const [saveState, setSaveState] = useState<SaveState>("idle");
  const latest = useRef<Draft>({});
  const active = useRef(true);

  // Initialise once, when the opened test arrives (state set during render: no extra paint).
  if (test && draft === null) setDraft(draftFromSaved(test.answers));
  // The saves and the beacon read the latest answers outside render.
  useEffect(() => {
    if (draft) latest.current = draft;
  }, [draft]);

  const questionIds = test?.questions.map((q) => q.id) ?? [];
  const idsKey = questionIds.join(",");
  const getAnswers = useCallback(
    (): AnswerIn[] => toAnswersIn(idsKey ? idsKey.split(",").map(Number) : [], latest.current),
    [idsKey],
  );

  const save = useDebouncedCallback(
    () => {
      if (!test || !active.current) return;
      setSaveState("saving");
      saveAnswers(test.id, getAnswers()).then(
        () => setSaveState("saved"),
        () => setSaveState("error"),
      );
    },
    SAVE_DELAY_MS,
    { flushOnUnmount: true },
  );

  const setAnswer = (questionId: number, answer: DraftAnswer) => {
    const next = { ...latest.current, [questionId]: answer };
    latest.current = next;
    setDraft(next);
    save.run();
  };

  /** Stop saving (the test is being evaluated or left): the caller sends the answers itself. */
  const stop = () => {
    active.current = false;
    save.cancel();
  };

  /** Save again after a failed evaluation call: the test is still open. */
  const resume = () => {
    active.current = true;
  };

  return { draft: draft ?? {}, setAnswer, getAnswers, saveState, flush: save.flush, stop, resume };
}
