// The pinned practice test on the right (US-28, frontend.md §3). It stays open while the
// learner moves around the app. *Exit test* saves and closes (the test shows *Continue*);
// *Evaluate* sends the answers, then the panel shows the evaluation and *View result*.
import { X } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router";

import { errorMessage } from "@/api/errors";
import { paths } from "@/app/paths";
import { useUiStore } from "@/app/uiStore";
import { Button } from "@/components/ui/Button";
import { IconButton } from "@/components/ui/IconButton";
import { Panel } from "@/components/ui/Panel";
import { Spinner } from "@/components/ui/Spinner";
import { useTopic } from "@/features/topics";
import { useEvaluateTest, useTests } from "@/features/tests/api";
import { TestRunner } from "@/features/tests/runner/TestRunner";
import { useAnswerDraft } from "@/features/tests/useAnswerDraft";
import { useOpenedTest } from "@/features/tests/useOpenedTest";
import { useTestPresence } from "@/features/tests/useTestPresence";

export function PracticeTestPanel({
  testId,
  topicId,
  className,
}: {
  testId: number;
  topicId: number;
  className?: string;
}) {
  const topic = useTopic(topicId);
  const opened = useOpenedTest(testId);
  const answers = useAnswerDraft(opened.data);
  const evaluate = useEvaluateTest(topicId);
  const [submitted, setSubmitted] = useState(false);
  const tests = useTests(topicId, submitted);
  const close = useUiStore((s) => s.closePracticeTest);
  const collapsed = useUiStore((s) => s.collapsed.test);
  const setCollapsed = useUiStore((s) => s.setCollapsed);
  const navigate = useNavigate();

  const taking = Boolean(opened.data) && !submitted;
  useTestPresence(testId, answers.getAnswers, taking);

  const exit = () => {
    answers.flush();
    close();
  };
  const onEvaluate = () => {
    answers.stop();
    evaluate.mutate(
      { testId, answers: answers.getAnswers() },
      { onSuccess: () => setSubmitted(true), onError: answers.resume },
    );
  };

  const status = tests.data?.find((t) => t.id === testId)?.status;
  const title = topic.data ? `Practice test · ${topic.data.title}` : "Practice test";

  return (
    <Panel
      title={title}
      className={className}
      collapsed={collapsed}
      onCollapsedChange={(c) => setCollapsed("test", c)}
      actions={
        <IconButton label={submitted ? "Close" : "Exit test"} onClick={submitted ? close : exit}>
          <X className="size-4" aria-hidden />
        </IconButton>
      }
    >
      {opened.isPending || opened.isIdle ? (
        <Spinner label="Opening the test" />
      ) : opened.isError ? (
        <div role="alert" className="flex flex-col items-start gap-3 text-sm">
          <p className="text-danger">{errorMessage(opened.error)}</p>
          <Button variant="secondary" size="sm" onClick={close}>
            Close
          </Button>
        </div>
      ) : submitted ? (
        <div className="flex flex-col items-start gap-3 text-sm" aria-live="polite">
          {status === "evaluated" ? (
            <>
              <p>The test is evaluated.</p>
              <Button
                size="sm"
                onClick={() => {
                  close();
                  void navigate(paths.testResult(topicId, testId));
                }}
              >
                View result
              </Button>
            </>
          ) : status === "evaluation_failed" ? (
            <p className="text-danger">
              The evaluation failed. Retry it from the Test menu; your answers are kept.
            </p>
          ) : (
            <p className="flex items-center gap-2 text-text-muted">
              <Spinner size="sm" label="Evaluating" /> Evaluating your answers…
            </p>
          )}
        </div>
      ) : (
        <>
          <TestRunner
            questions={opened.data.questions}
            draft={answers.draft}
            onAnswer={answers.setAnswer}
            saveState={answers.saveState}
            onEvaluate={onEvaluate}
            onExit={exit}
            evaluating={evaluate.isPending}
          />
          {evaluate.isError && (
            <p role="alert" className="mt-2 text-sm text-danger">
              {errorMessage(evaluate.error)}
            </p>
          )}
        </>
      )}
    </Panel>
  );
}
