// The exam (US-29, frontend.md F2, §10). Opening it starts it. *Exit test*, *Evaluate* and an
// in-app navigation all show the same confirmation, and confirming evaluates it. A reload or a
// tab close first gets the browser's own question; leaving then sends the beacon, which
// evaluates it. An exam that was left and is opened again answers 409: it is being evaluated,
// and the page moves to the result when it is ready.
import { useEffect, useState } from "react";
import { useNavigate } from "react-router";

import { errorMessage, isApiError } from "@/api/errors";
import { paths } from "@/app/paths";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { Spinner } from "@/components/ui/Spinner";
import { useTopic } from "@/features/topics";
import { useEvaluateTest, useTestResult } from "@/features/tests/api";
import { TestRunner } from "@/features/tests/runner/TestRunner";
import { useAnswerDraft } from "@/features/tests/useAnswerDraft";
import { useExamBlocker } from "@/features/tests/useExamBlocker";
import { useOpenedTest } from "@/features/tests/useOpenedTest";
import { useTestPresence } from "@/features/tests/useTestPresence";

/** The wording of US-29. */
export const EXAM_LEAVE_TEXT =
  "If you continue, the test will be evaluated and you cannot continue.";

export function ExamView({ testId }: { testId: number }) {
  const opened = useOpenedTest(testId);
  const error = opened.error;
  if (isApiError(error) && error.status === 409) {
    return <ExamEnded testId={testId} message={error.message} />;
  }
  if (opened.isPending || opened.isIdle) return <Spinner label="Opening the exam" />;
  if (opened.isError) {
    return (
      <p role="alert" className="text-sm text-danger">
        {errorMessage(opened.error)}
      </p>
    );
  }
  return <ExamRunning test={opened.data} />;
}

function ExamRunning({ test }: { test: NonNullable<ReturnType<typeof useOpenedTest>["data"]> }) {
  const topic = useTopic(test.topic_id);
  const answers = useAnswerDraft(test);
  const evaluate = useEvaluateTest(test.topic_id);
  const navigate = useNavigate();
  const [finished, setFinished] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const { blocker, release } = useExamBlocker(!finished);
  useTestPresence(test.id, answers.getAnswers, !finished);

  /** Evaluates with the current answers; afterwards nothing blocks leaving the page. */
  const finish = async () => {
    answers.stop();
    try {
      await evaluate.mutateAsync({ testId: test.id, answers: answers.getAnswers() });
    } catch (e) {
      answers.resume();
      throw e; // ConfirmDialog shows it and stays open
    }
    setFinished(true);
    release();
  };

  const blocked = blocker.state === "blocked";
  return (
    <>
      <header className="flex flex-col gap-1">
        <p className="text-sm text-text-muted">Exam</p>
        <h1 className="text-2xl font-semibold">{topic.data?.title ?? "…"}</h1>
        <p className="text-sm text-text-muted">
          Leaving this page ends the exam and evaluates it. Unanswered questions count as wrong.
        </p>
      </header>
      <TestRunner
        questions={test.questions}
        draft={answers.draft}
        onAnswer={answers.setAnswer}
        saveState={answers.saveState}
        onEvaluate={() => setConfirming(true)}
        onExit={() => setConfirming(true)}
        disabled={finished}
      />
      <ConfirmDialog
        open={confirming || blocked}
        onOpenChange={(open) => {
          if (open) return;
          setConfirming(false);
          if (blocker.state === "blocked") blocker.reset();
        }}
        title="End the exam?"
        description={EXAM_LEAVE_TEXT}
        confirmLabel="Evaluate"
        onConfirm={async () => {
          await finish();
          if (blocker.state === "blocked") {
            blocker.proceed(); // where the learner was going
          } else {
            void navigate(paths.testResult(test.topic_id, test.id), { replace: true });
          }
        }}
      />
    </>
  );
}

/** §10 "Exam reopened": the backend is evaluating it; move on when the result exists. */
function ExamEnded({ testId, message }: { testId: number; message: string }) {
  const result = useTestResult(testId);
  const navigate = useNavigate();
  const ready = result.data;
  useEffect(() => {
    if (ready) void navigate(paths.testResult(ready.topic_id, testId), { replace: true });
  }, [ready, navigate, testId]);
  return (
    <div className="flex flex-col items-start gap-3" aria-live="polite">
      <h1 className="text-xl font-semibold">This exam has ended and is being evaluated</h1>
      <p className="text-sm text-text-muted">{message}</p>
      <Spinner label="Waiting for the result" />
    </div>
  );
}
