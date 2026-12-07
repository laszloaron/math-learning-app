// Pure rules of the test UI (presentation only; the states are the backend's, backend.md §3.4).
import type {
  AnswerIn,
  Difficulty,
  QuestionType,
  SavedAnswer,
  TestItem,
  TestMode,
} from "@/api/types";

/** One answer while the test is open. `text` is the raw input (the backend parses numbers). */
export interface DraftAnswer {
  choice_index: number | null;
  text: string;
}

export type Draft = Record<number, DraftAnswer>;

export const EMPTY_ANSWER: DraftAnswer = { choice_index: null, text: "" };

export function draftFromSaved(answers: SavedAnswer[]): Draft {
  const draft: Draft = {};
  for (const a of answers) {
    draft[a.question_id] = { choice_index: a.choice_index, text: a.text ?? "" };
  }
  return draft;
}

export function isAnswered(a: DraftAnswer | undefined): boolean {
  return a !== undefined && (a.choice_index !== null || a.text.trim() !== "");
}

/** The full answer set for the API: every question, a cleared one with nulls (frontend.md §5.2). */
export function toAnswersIn(questionIds: number[], draft: Draft): AnswerIn[] {
  return questionIds.map((id) => {
    const a = draft[id] ?? EMPTY_ANSWER;
    const text = a.text.trim();
    return { question_id: id, choice_index: a.choice_index, text: text ? a.text : null };
  });
}

/** The backend's per-answer limit (`MAX_ANSWER_CHARS`, services/tests.py). */
export const MAX_ANSWER = 4000;

export const QUESTION_TYPES: { value: QuestionType; label: string }[] = [
  { value: "multiple_choice", label: "Multiple choice" },
  { value: "numerical", label: "Numerical exercise" },
  { value: "theoretical", label: "Theoretical question" },
];

export const MODES: { value: TestMode; label: string }[] = [
  { value: "practice", label: "Practice" },
  { value: "exam", label: "Exam" },
];

export const DIFFICULTIES: { value: Difficulty; label: string }[] = [
  { value: "easy", label: "Easy" },
  { value: "medium", label: "Medium" },
  { value: "hard", label: "Hard" },
];

export type TestAction = "start" | "continue" | "in_progress" | "view_result" | "retry" | "busy";

/** US-25: the menu row of a test, from its status and mode. */
export function testAction(t: TestItem): { action: TestAction; label: string } {
  switch (t.status) {
    case "generating":
      return { action: "busy", label: "Generating…" };
    case "not_started":
      return { action: "start", label: "Start" };
    case "in_progress":
      return t.mode === "practice"
        ? { action: "continue", label: "Continue" }
        : { action: "in_progress", label: "In progress" };
    case "evaluating":
      return { action: "busy", label: "Evaluating…" };
    case "evaluated":
      return { action: "view_result", label: "View result" };
    case "generation_failed":
    case "evaluation_failed":
      return { action: "retry", label: "Retry" };
  }
}

export function testLabel(t: Pick<TestItem, "mode" | "difficulty" | "created_at">): string {
  const mode = MODES.find((m) => m.value === t.mode)?.label ?? t.mode;
  const level = DIFFICULTIES.find((d) => d.value === t.difficulty)?.label ?? t.difficulty;
  const when = new Date(t.created_at).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
  return `${mode} · ${level} · ${when}`;
}
