// While a test is open (frontend.md §5.2, backend.md §6.6 "Closing the page"): a heartbeat every
// 15 s, and on `pagehide` a beacon with the answers. The backend then keeps a practice test
// (*Continue*) and evaluates an exam (US-28, US-29). Without the beacon (a crash, a lost
// network) the missing heartbeat lets `ExamWatcher` evaluate the exam after 60 s.
import type { AnswerIn } from "@/api/types";
import { sendHeartbeat, sendLeaveBeacon } from "@/features/tests/api";
import { useInterval } from "@/lib/hooks/useInterval";
import { usePageHide } from "@/lib/hooks/usePageHide";

export const HEARTBEAT_MS = 15_000;

export function useTestPresence(
  testId: number,
  getAnswers: () => AnswerIn[],
  active: boolean,
): void {
  useInterval(
    () => {
      // A missed heartbeat is harmless; the next one or the beacon follows.
      sendHeartbeat(testId).catch(() => undefined);
    },
    active ? HEARTBEAT_MS : null,
  );
  usePageHide(() => {
    sendLeaveBeacon(testId, getAnswers());
  }, active);
}
