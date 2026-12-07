// The Test button of the topic header (US-25): the topic's tests with their state and action,
// and *Generate new* (US-26). A practice test opens pinned on the right (US-28), an exam opens
// its own route (US-29, F2).
import { ClipboardList } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router";

import { errorMessage } from "@/api/errors";
import type { TestItem } from "@/api/types";
import { paths } from "@/app/paths";
import { useUiStore } from "@/app/uiStore";
import { GenerationsMenu, type GenerationRow } from "@/components/GenerationsMenu";
import { Button } from "@/components/ui/Button";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { Spinner } from "@/components/ui/Spinner";
import { Badge } from "@/components/ui/Status";
import { LlmGatedButton } from "@/features/llm";
import { useRetryTest, useTests } from "@/features/tests/api";
import { TestConfigDialog } from "@/features/tests/TestConfigDialog";
import { testAction, testLabel } from "@/features/tests/testRules";

export function TestMenu({
  topicId,
  unlocked,
  busy,
}: {
  topicId: number;
  unlocked: boolean;
  /** `test_busy` of the topic: a test is generating or being evaluated. */
  busy: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [configOpen, setConfigOpen] = useState(false);
  const [examToStart, setExamToStart] = useState<TestItem | null>(null);
  const tests = useTests(topicId, open);
  const retry = useRetryTest(topicId);
  const navigate = useNavigate();
  const openPracticeTest = useUiStore((s) => s.openPracticeTest);
  const setRightPanelOpen = useUiStore((s) => s.setRightPanelOpen);

  const take = (t: TestItem) => {
    setOpen(false);
    if (t.mode === "exam") {
      setExamToStart(t);
    } else {
      openPracticeTest({ testId: t.id, topicId });
      setRightPanelOpen(true); // the sheet below 1024 px
    }
  };

  const rows: GenerationRow[] = (tests.data ?? []).map((t) => {
    const { action, label } = testAction(t);
    let state: GenerationRow["state"] = null;
    let button: GenerationRow["action"] = null;
    switch (action) {
      case "busy":
        state = (
          <span className="inline-flex items-center gap-1.5">
            <Spinner size="sm" label={label} /> {label}
          </span>
        );
        break;
      case "start":
      case "continue":
        state = action === "continue" ? `${t.answered_count} answered` : "Not started";
        button = (
          <Button size="sm" onClick={() => take(t)}>
            {label}
          </Button>
        );
        break;
      case "in_progress":
        state = <Badge tone="warn">In progress</Badge>;
        break;
      case "view_result":
        state = `Score: ${t.score ?? 0} / 5`;
        button = (
          <Button
            size="sm"
            variant="secondary"
            onClick={() => {
              setOpen(false);
              void navigate(paths.testResult(topicId, t.id));
            }}
          >
            {label}
          </Button>
        );
        break;
      case "retry":
        state = <span className="text-danger">{t.error || "The test failed."}</span>;
        button = (
          <LlmGatedButton
            size="sm"
            variant="secondary"
            loading={retry.isPending && retry.variables === t.id}
            onClick={() => retry.mutate(t.id)}
          >
            {label}
          </LlmGatedButton>
        );
        break;
    }
    return { key: t.id, label: testLabel(t), state, action: button };
  });

  return (
    <>
      <GenerationsMenu
        label="Test"
        icon={<ClipboardList className="size-4" aria-hidden />}
        busy={busy}
        busyLabel="A test is being generated or evaluated"
        disabledReason={unlocked ? null : "Read the explanation first."}
        open={open}
        onOpenChange={setOpen}
        heading="Tests"
        rows={rows}
        loading={tests.isPending}
        error={tests.isError ? errorMessage(tests.error) : null}
        emptyText="No tests yet."
        footer={
          <LlmGatedButton
            size="sm"
            onClick={() => {
              setOpen(false);
              setConfigOpen(true);
            }}
          >
            Generate new
          </LlmGatedButton>
        }
      />
      {configOpen && <TestConfigDialog topicId={topicId} onOpenChange={setConfigOpen} />}
      <ConfirmDialog
        open={examToStart !== null}
        onOpenChange={(o) => !o && setExamToStart(null)}
        title="Start the exam?"
        description="The exam counts as started when it opens. Leaving it (Exit test, Back, closing the tab) evaluates it, and it can't be continued."
        confirmLabel="Start exam"
        onConfirm={() => {
          if (examToStart) void navigate(paths.exam(examToStart.id));
        }}
      />
    </>
  );
}
