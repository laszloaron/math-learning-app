// frontend.md §11: during an exam, *Back* shows the US-29 confirmation; confirming evaluates.
// Also: a reopened exam (409) says it is being evaluated.
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import type { TopicDetail } from "@/api/types";
import { renderApp } from "@/test/render";
import { errorBody, http, server } from "@/test/server";
import { EXAM_LEAVE_TEXT } from "@/features/tests/ExamView";
import { ITEM, TAKING } from "@/features/tests/testFixtures";

const TOPIC: TopicDetail = {
  id: 5,
  title: "Eigenvectors",
  status: "ready",
  explanation_unlocked: true,
  created_at: "2026-12-06T09:00:00Z",
  explanation_busy: false,
  video_active: false,
  video_busy: false,
  test_busy: false,
  detail_level: "refresh",
  user_prompt: null,
  model: "gpt-5",
  created_from_topic_id: null,
  explanation_md: "Text",
  prerequisites: [],
  lineage: [],
  error: null,
};

function examHandlers(onEvaluate: (body: unknown) => void) {
  server.use(
    http.post("/api/tests/{test_id}/open", ({ response }) => response(200).json(TAKING)),
    http.get("/api/topics/{topic_id}", ({ response }) => response(200).json(TOPIC)),
    http.put("/api/tests/{test_id}/answers", ({ response }) => response(204).empty()),
    http.post("/api/tests/{test_id}/heartbeat", ({ response }) => response(204).empty()),
    http.post("/api/tests/{test_id}/evaluate", async ({ request, response }) => {
      onEvaluate(await request.json());
      return response(202).json(ITEM);
    }),
  );
}

test("Back during an exam asks first; cancel stays, confirm evaluates and leaves", async () => {
  const evaluated: unknown[] = [];
  examHandlers((body) => evaluated.push(body));
  const { router } = renderAppAt(["/settings", "/exam/7"]);

  expect(await screen.findByText("Pick one")).toBeInTheDocument();

  void router.navigate(-1);
  expect(await screen.findByText(EXAM_LEAVE_TEXT)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
  expect(router.state.location.pathname).toBe("/exam/7");
  expect(evaluated).toHaveLength(0);

  void router.navigate(-1);
  await userEvent.click(await screen.findByRole("button", { name: "Evaluate" }));
  await waitFor(() => expect(evaluated).toHaveLength(1));
  expect(evaluated[0]).toEqual({
    answers: [
      { question_id: 71, choice_index: 2, text: null },
      { question_id: 72, choice_index: null, text: null },
    ],
  });
  await waitFor(() => expect(router.state.location.pathname).toBe("/settings"));
});

test("an exam opened again says it is being evaluated", async () => {
  server.use(
    http.post("/api/tests/{test_id}/open", ({ response }) =>
      response(409).json(errorBody("conflict", "You left this exam, so it is being evaluated.")),
    ),
    http.get("/api/tests/{test_id}/result", ({ response }) =>
      response(409).json(errorBody("invalid_state", "Not evaluated yet.")),
    ),
  );
  renderAppAt(["/exam/7"]);
  expect(await screen.findByText("This exam has ended and is being evaluated")).toBeInTheDocument();
});

/** renderApp with a history, so *Back* has somewhere to go. */
function renderAppAt([first, ...rest]: [string, ...string[]]) {
  const result = renderApp(first);
  for (const path of rest) void result.router.navigate(path);
  return result;
}
