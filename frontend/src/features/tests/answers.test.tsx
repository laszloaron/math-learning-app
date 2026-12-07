// frontend.md §11: `useAnswerDraft` + `useTestPresence`: debounce, beacon payload on
// `pagehide`, heartbeat interval (fake timers). Testing Library's waitFor would wait on the
// faked setTimeout; vi.waitFor uses the real timers.
import { act, renderHook } from "@testing-library/react";

import type { AnswerIn } from "@/api/types";
import { http, server } from "@/test/server";
import { TAKING } from "@/features/tests/testFixtures";
import { SAVE_DELAY_MS, useAnswerDraft } from "@/features/tests/useAnswerDraft";
import { HEARTBEAT_MS, useTestPresence } from "@/features/tests/useTestPresence";

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval"] });
});
afterEach(() => vi.useRealTimers());

function recordSaves() {
  const saves: AnswerIn[][] = [];
  server.use(
    http.put("/api/tests/{test_id}/answers", async ({ request, response }) => {
      const body = (await request.json()) as { answers: AnswerIn[] };
      saves.push(body.answers);
      return response(204).empty();
    }),
  );
  return saves;
}

test("the draft starts from the saved answers", () => {
  const { result } = renderHook(() => useAnswerDraft(TAKING));
  expect(result.current.draft[71]).toEqual({ choice_index: 2, text: "" });
});

test("changes are saved once, 800 ms after the last one, as the full answer set", async () => {
  const saves = recordSaves();
  const { result } = renderHook(() => useAnswerDraft(TAKING));

  act(() => result.current.setAnswer(72, { choice_index: null, text: "0,5" }));
  act(() => vi.advanceTimersByTime(SAVE_DELAY_MS - 100));
  act(() => result.current.setAnswer(72, { choice_index: null, text: "1/2" }));
  act(() => vi.advanceTimersByTime(SAVE_DELAY_MS - 100));
  expect(saves).toHaveLength(0);

  act(() => vi.advanceTimersByTime(100));
  await vi.waitFor(() => expect(saves).toHaveLength(1));
  expect(saves[0]).toEqual([
    { question_id: 71, choice_index: 2, text: null },
    { question_id: 72, choice_index: null, text: "1/2" },
  ]);
});

test("a cleared answer is sent with nulls", async () => {
  const saves = recordSaves();
  const { result } = renderHook(() => useAnswerDraft(TAKING));
  act(() => result.current.setAnswer(71, { choice_index: null, text: "" }));
  act(() => vi.advanceTimersByTime(SAVE_DELAY_MS));
  await vi.waitFor(() => expect(saves).toHaveLength(1));
  expect(saves[0]?.[0]).toEqual({ question_id: 71, choice_index: null, text: null });
});

test("a pending save runs when the test closes", async () => {
  const saves = recordSaves();
  const { result, unmount } = renderHook(() => useAnswerDraft(TAKING));
  act(() => result.current.setAnswer(72, { choice_index: null, text: "3" }));
  unmount();
  await vi.waitFor(() => expect(saves).toHaveLength(1));
});

test("after stop() nothing more is saved", async () => {
  const saves = recordSaves();
  const { result } = renderHook(() => useAnswerDraft(TAKING));
  act(() => result.current.setAnswer(72, { choice_index: null, text: "3" }));
  act(() => result.current.stop());
  act(() => vi.advanceTimersByTime(SAVE_DELAY_MS * 2));
  expect(saves).toHaveLength(0);
});

test("a heartbeat every 15 s while active", async () => {
  let beats = 0;
  server.use(
    http.post("/api/tests/{test_id}/heartbeat", ({ response }) => {
      beats += 1;
      return response(204).empty();
    }),
  );
  const { rerender } = renderHook(({ active }) => useTestPresence(7, () => [], active), {
    initialProps: { active: true },
  });
  act(() => vi.advanceTimersByTime(HEARTBEAT_MS * 2));
  await vi.waitFor(() => expect(beats).toBe(2));

  rerender({ active: false });
  act(() => vi.advanceTimersByTime(HEARTBEAT_MS * 2));
  expect(beats).toBe(2);
});

test("pagehide sends the answers with sendBeacon", async () => {
  const beacon = vi.fn((url: string, body?: BodyInit | null) => {
    void url;
    void body;
    return true;
  });
  Object.defineProperty(navigator, "sendBeacon", { value: beacon, configurable: true });
  const answers: AnswerIn[] = [{ question_id: 71, choice_index: 1, text: null }];
  renderHook(() => useTestPresence(7, () => answers, true));

  window.dispatchEvent(new Event("pagehide"));

  expect(beacon).toHaveBeenCalledOnce();
  const [url, body] = beacon.mock.calls[0] ?? [];
  expect(url).toBe("/api/tests/7/leave");
  expect(JSON.parse(await (body as Blob).text())).toEqual({ answers });
});
