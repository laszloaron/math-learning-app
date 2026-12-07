// The top of the topic page (frontend.md §6.3): breadcrumb, title and the actions. The Video,
// Test and Ask buttons come in as `actions` (steps 5.5–5.7); the page puts them there.
import { ChevronRight } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router";

import type { IdTitle } from "@/api/types";
import { paths } from "@/app/paths";
import { focusRing } from "@/components/ui/variants";
import { TopicActionsMenu } from "@/features/topics/TopicActionsMenu";
import { cn } from "@/lib/cn";
import { trailState, useTrail } from "@/lib/trail";

export function TopicHeader({
  topic,
  lineage,
  actions,
}: {
  topic: IdTitle;
  lineage: IdTitle[];
  actions?: ReactNode;
}) {
  return (
    <header className="flex flex-col gap-2">
      <Breadcrumb topic={topic} lineage={lineage} />
      <div className="flex flex-wrap items-start gap-3">
        <h1 className="min-w-0 flex-1 text-2xl font-semibold break-words">{topic.title}</h1>
        <div className="flex shrink-0 items-center gap-2">
          {actions}
          <TopicActionsMenu topic={topic} />
        </div>
      </div>
    </header>
  );
}

/**
 * US-17: the chain of topics the learner came through (F3: the history entry's trail, else the
 * backend's lineage). A click opens that topic with the shown trail cut before it.
 */
export function Breadcrumb({ topic, lineage }: { topic: IdTitle; lineage: IdTitle[] }) {
  const trail = useTrail(lineage).filter((t) => t.id !== topic.id);
  if (trail.length === 0) return null;
  return (
    <nav aria-label="Breadcrumb">
      <ol className="flex flex-wrap items-center gap-1 text-sm text-text-muted">
        {trail.map((t, i) => (
          <li key={t.id} className="flex items-center gap-1">
            <Link
              to={paths.topic(t.id)}
              state={trailState(trail.slice(0, i))}
              className={cn("rounded-sm hover:text-text hover:underline", focusRing)}
            >
              {t.title}
            </Link>
            <ChevronRight className="size-3.5" aria-hidden />
          </li>
        ))}
        <li aria-current="page" className="text-text">
          {topic.title}
        </li>
      </ol>
    </nav>
  );
}
