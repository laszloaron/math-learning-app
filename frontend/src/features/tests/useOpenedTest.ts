import { useEffect, useRef } from "react";

import { useOpenTest } from "@/features/tests/api";

/**
 * Opens the test once per mount (frontend.md §5.1). The ref keeps StrictMode's second effect
 * run from opening it twice: for an exam, a second open would count as leaving it (409).
 */
export function useOpenedTest(testId: number) {
  const open = useOpenTest();
  const { mutate } = open;
  const opened = useRef<number | null>(null);
  useEffect(() => {
    if (opened.current === testId) return;
    opened.current = testId;
    mutate(testId);
  }, [testId, mutate]);
  return open;
}
