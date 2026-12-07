import { useParams } from "react-router";

import { ExamView } from "@/features/tests";
import { useDocumentTitle } from "@/lib/hooks/useDocumentTitle";

/** /exam/:testId (US-29, F2): inside ExamLayout, with nothing else of the app on screen. */
export function ExamPage() {
  useDocumentTitle("Exam");
  const testId = Number(useParams().testId);
  // Keyed on the test: another exam id starts from a fresh open.
  return <ExamView key={testId} testId={testId} />;
}
