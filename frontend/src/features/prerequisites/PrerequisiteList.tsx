// The prerequisites under the title (US-13–16, US-42). Each item shows the backend's `state`:
//   open         → a button that opens it (US-14) + "I know this" (US-15)
//   linked       → a link to the topic made from it
//   known        → a label
//   link_deleted → a label + "The linked topic was deleted." (US-42)
// After unlocking every item is read-only: links stay links, the rest are labels (US-16).
import { Link } from "react-router";

import type { IdTitle, Prerequisite } from "@/api/types";
import { paths } from "@/app/paths";
import { ChipButton } from "@/components/ChipButton";
import { Button } from "@/components/ui/Button";
import { useMarkKnown } from "@/features/prerequisites/api";
import { useOpenPrerequisite } from "@/features/prerequisites/useOpenPrerequisite";
import { useNavigateWithTrail } from "@/lib/trail";

export function PrerequisiteItem({
  prerequisite: p,
  readOnly,
  onOpen,
  onKnown,
  onFollow,
  opening,
  marking,
}: {
  prerequisite: Prerequisite;
  readOnly: boolean;
  onOpen: (pid: number) => void;
  onKnown: (pid: number) => void;
  /** Follow a link with the breadcrumb trail (a plain href is the fallback). */
  onFollow: (topicId: number) => void;
  opening?: boolean;
  marking?: boolean;
}) {
  const reason = p.reason || undefined;
  switch (p.state) {
    case "open":
      if (readOnly)
        return (
          <ChipButton state="label" title={reason}>
            {p.title}
          </ChipButton>
        );
      return (
        <span className="inline-flex items-center gap-1">
          <ChipButton state="action" title={reason} onClick={() => onOpen(p.id)} loading={opening}>
            {p.title}
          </ChipButton>
          <Button variant="ghost" size="sm" loading={marking} onClick={() => onKnown(p.id)}>
            I know this
          </Button>
        </span>
      );
    case "linked":
      return (
        <ChipButton
          state="link"
          title={reason}
          link={({ className, children }) =>
            p.linked_topic_id !== null ? (
              <Link
                to={paths.topic(p.linked_topic_id)}
                className={className}
                onClick={(e) => {
                  e.preventDefault();
                  onFollow(p.linked_topic_id as number);
                }}
              >
                {children}
              </Link>
            ) : (
              <span className={className}>{children}</span>
            )
          }
        >
          {p.linked_topic_title ?? p.title}
        </ChipButton>
      );
    case "known":
      return (
        <ChipButton state="label" title={reason}>
          {p.title}
        </ChipButton>
      );
    case "link_deleted":
      return (
        <ChipButton state="disabled" title={reason} note="The linked topic was deleted.">
          {p.title}
        </ChipButton>
      );
  }
}

export function PrerequisiteList({
  topic,
  prerequisites,
  readOnly,
}: {
  topic: IdTitle;
  prerequisites: Prerequisite[];
  readOnly: boolean;
}) {
  const { open, pendingId } = useOpenPrerequisite(topic);
  const markKnown = useMarkKnown();
  const navigateWithTrail = useNavigateWithTrail();

  if (prerequisites.length === 0) {
    return <p className="text-sm text-text-muted">No prerequisites found.</p>;
  }
  return (
    <section aria-labelledby="prerequisites-heading" className="flex flex-col gap-2">
      <h2 id="prerequisites-heading" className="text-sm font-medium text-text-muted">
        Prerequisites
      </h2>
      <ul className="flex flex-wrap gap-2">
        {[...prerequisites]
          .sort((a, b) => a.position - b.position)
          .map((p) => (
            <li key={p.id}>
              <PrerequisiteItem
                prerequisite={p}
                readOnly={readOnly}
                onOpen={open}
                onKnown={(pid) => markKnown.mutate({ topicId: topic.id, pid })}
                onFollow={(id) => navigateWithTrail(paths.topic(id), topic, id)}
                opening={pendingId === p.id}
                marking={markKnown.isPending && markKnown.variables.pid === p.id}
              />
            </li>
          ))}
      </ul>
    </section>
  );
}
