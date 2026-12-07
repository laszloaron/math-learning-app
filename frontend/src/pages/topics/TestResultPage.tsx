import { useParams } from "react-router";

import { errorMessage } from "@/api/errors";
import { AsyncState } from "@/components/AsyncState";
import { Skeleton, EmptyState } from "@/components/ui/Status";
import { LlmGatedButton } from "@/features/llm";
import { ResultView, useRetryTest, useTestResult, useTests } from "@/features/tests";
import { useDocumentTitle } from "@/lib/hooks/useDocumentTitle";

/**
 * /topics/:topicId/tests/:testId/result (US-30, US-31). In the middle, so the Q&A panel can be
 * open beside it for *Explain*. While the test is still being evaluated (after an exam or a
 * practice *Evaluate*), it shows that and updates through `test.updated`.
 */
export function TestResultPage() {
  useDocumentTitle("Test result");
  const params = useParams();
  const topicId = Number(params.topicId);
  const testId = Number(params.testId);
  const tests = useTests(topicId);
  const retry = useRetryTest(topicId);
  const item = tests.data?.find((t) => t.id === testId);
  const evaluated = item?.status === "evaluated";
  const result = useTestResult(testId, evaluated);

  let body;
  if (tests.isPending || (evaluated && result.isPending)) {
    body = <Skeleton className="h-64 w-full" />;
  } else if (tests.isError || result.isError) {
    body = (
      <EmptyState
        title="The result could not be loaded"
        text={errorMessage(tests.error ?? result.error)}
      />
    );
  } else if (!item) {
    body = <EmptyState title="Test not found" text="It may have been deleted with its topic." />;
  } else if (evaluated && result.data) {
    body = <ResultView result={result.data} />;
  } else {
    body = (
      <AsyncState
        status={item.status === "evaluation_failed" ? "failed" : "busy"}
        busyText={
          item.status === "evaluating"
            ? "Evaluating your answers…"
            : "The test is not evaluated yet."
        }
        error={item.error}
        retry={
          <LlmGatedButton
            variant="secondary"
            loading={retry.isPending}
            onClick={() => retry.mutate(testId)}
          >
            Retry
          </LlmGatedButton>
        }
      />
    );
  }
  return <div className="mx-auto flex w-full max-w-prose flex-col gap-6 p-6">{body}</div>;
}
