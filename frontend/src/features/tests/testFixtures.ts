// Shared data for the tests of this feature (test files only).
import type { TestForTaking, TestItem } from "@/api/types";

export const TAKING: TestForTaking = {
  id: 7,
  topic_id: 5,
  mode: "exam",
  status: "in_progress",
  questions: [
    {
      id: 71,
      position: 0,
      type: "multiple_choice",
      stem: "Pick one",
      options: ["a", "b", "c", "d"],
    },
    { id: 72, position: 1, type: "numerical", stem: "How much?", options: null },
  ],
  answers: [{ question_id: 71, choice_index: 2, text: null }],
};

export const ITEM: TestItem = {
  id: 7,
  topic_id: 5,
  mode: "exam",
  difficulty: "medium",
  status: "evaluating",
  score: null,
  created_at: "2026-12-06T10:00:00Z",
  answered_count: 1,
  error: null,
};
