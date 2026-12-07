import type { ChatMessage } from "@/api/types";
import { askBlockedReason, lastLearnerMessage } from "@/features/chat/chatRules";

function msg(id: number, over: Partial<ChatMessage>): ChatMessage {
  return {
    id,
    role: "user",
    kind: "question",
    status: "answered",
    text: "q",
    created_at: "2026-12-06T00:00:00Z",
    reply_to_id: null,
    error: null,
    concepts: [],
    ...over,
  };
}

test("the last learner message skips the answers after it", () => {
  const messages = [
    msg(1, {}),
    msg(2, { role: "assistant", kind: "answer", status: "visible", reply_to_id: 1 }),
  ];
  expect(lastLearnerMessage(messages)?.id).toBe(1);
  expect(lastLearnerMessage([])).toBeNull();
});

test.each([
  ["pending", "Wait for the answer to your last question."],
  ["waiting", "Choose a topic above or click Continue first."],
  ["answered", null],
  ["failed", null],
] as const)("a last question that is %s blocks: %s", (status, reason) => {
  expect(askBlockedReason([msg(1, { status })])).toBe(reason);
});

test("an empty chat can be asked", () => {
  expect(askBlockedReason([])).toBeNull();
});
