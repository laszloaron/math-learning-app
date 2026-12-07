// The topic `⋯` menu (frontend.md §6.3): rename (US-05) and delete (US-06).
import { MoreHorizontal, Pencil, Trash2 } from "lucide-react";
import { useState } from "react";
import { useNavigate, useParams } from "react-router";

import { errorMessage } from "@/api/errors";
import type { IdTitle } from "@/api/types";
import { paths } from "@/app/paths";
import { useUiStore } from "@/app/uiStore";
import { MAX_TOPIC } from "@/components/prompt";
import { Button } from "@/components/ui/Button";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { Dialog } from "@/components/ui/Dialog";
import { DropdownMenu } from "@/components/ui/DropdownMenu";
import { Field } from "@/components/ui/Field";
import { Input } from "@/components/ui/Input";
import { Spinner } from "@/components/ui/Spinner";
import { useDeleteImpact, useDeleteTopic, useRenameTopic } from "@/features/topics/api";

export function TopicActionsMenu({ topic }: { topic: IdTitle }) {
  const [dialog, setDialog] = useState<"rename" | "delete" | null>(null);
  const close = (open: boolean) => !open && setDialog(null);
  return (
    <>
      <DropdownMenu
        trigger={
          // A plain Button, not IconButton: the menu trigger needs the element itself (asChild),
          // and IconButton wraps it in a tooltip.
          <Button
            variant="ghost"
            size="sm"
            className="w-8 shrink-0 px-0"
            aria-label={`Actions for ${topic.title}`}
          >
            <MoreHorizontal className="size-4" aria-hidden />
          </Button>
        }
        items={[
          {
            label: "Rename",
            icon: <Pencil className="size-4" aria-hidden />,
            onSelect: () => setDialog("rename"),
          },
          {
            label: "Delete",
            icon: <Trash2 className="size-4" aria-hidden />,
            tone: "danger",
            onSelect: () => setDialog("delete"),
          },
        ]}
      />
      {dialog === "rename" && <RenameTopicDialog topic={topic} onOpenChange={close} />}
      {dialog === "delete" && <DeleteTopicDialog topic={topic} onOpenChange={close} />}
    </>
  );
}

/** US-05. Mounted only while open, so it starts from the current title each time. */
export function RenameTopicDialog({
  topic,
  onOpenChange,
}: {
  topic: IdTitle;
  onOpenChange: (open: boolean) => void;
}) {
  const rename = useRenameTopic();
  const [title, setTitle] = useState(topic.title);
  const trimmed = title.trim();
  const submit = () => {
    if (!trimmed || trimmed === topic.title) return onOpenChange(false);
    rename.mutate({ id: topic.id, title: trimmed }, { onSuccess: () => onOpenChange(false) });
  };
  return (
    <Dialog
      open
      onOpenChange={onOpenChange}
      title="Rename topic"
      size="sm"
      footer={
        <>
          <Button variant="secondary" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button type="submit" form="rename-topic" loading={rename.isPending} disabled={!trimmed}>
            Save
          </Button>
        </>
      }
    >
      <form
        id="rename-topic"
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
      >
        <Field label="Title">
          <Input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            maxLength={MAX_TOPIC}
            autoFocus
          />
        </Field>
      </form>
    </Dialog>
  );
}

/**
 * US-06. Loads the delete impact when it opens and names the topics whose prerequisite links to
 * this one: they keep the prerequisite, marked "The linked topic was deleted." (US-42).
 */
export function DeleteTopicDialog({
  topic,
  onOpenChange,
}: {
  topic: IdTitle;
  onOpenChange: (open: boolean) => void;
}) {
  const impact = useDeleteImpact(topic.id, true);
  const remove = useDeleteTopic();
  const navigate = useNavigate();
  const { topicId } = useParams();
  const pinned = useUiStore((s) => s.practiceTest);
  const closePracticeTest = useUiStore((s) => s.closePracticeTest);
  const clearAsk = useUiStore((s) => s.clearAsk);

  const linking = impact.data?.linked_from ?? [];
  return (
    <ConfirmDialog
      open
      onOpenChange={onOpenChange}
      title={`Delete “${topic.title}”?`}
      description="Its explanation, videos, tests and questions are deleted. Running generations are stopped. This can't be undone."
      confirmLabel="Delete topic"
      tone="danger"
      onConfirm={async () => {
        await remove.mutateAsync(topic.id);
        // The SSE event does the same for other tabs; here the learner shouldn't wait for it.
        if (pinned?.topicId === topic.id) closePracticeTest();
        clearAsk(topic.id);
        if (topicId === String(topic.id)) void navigate(paths.newTopic(), { replace: true });
      }}
    >
      {impact.isPending ? (
        <Spinner size="sm" label="Checking linked topics" />
      ) : impact.isError ? (
        <p className="text-sm text-danger">{errorMessage(impact.error)}</p>
      ) : linking.length > 0 ? (
        // The wording of US-06.
        <p role="alert" className="rounded-md bg-warning-soft px-3 py-2 text-sm">
          This topic is a prerequisite of: {linking.map((t) => t.title).join(", ")}. Their links to
          it will stop working.
        </p>
      ) : null}
    </ConfirmDialog>
  );
}
