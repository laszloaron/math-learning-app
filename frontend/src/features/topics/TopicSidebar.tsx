// The left panel (frontend.md §3, §6.3): *New topic*, a search over the loaded titles, and the
// topic list with a busy sign per topic (US-02–US-04). A click here starts a new breadcrumb
// trail (F3): the links carry no `state`.
import { Plus, Search } from "lucide-react";
import { useDeferredValue, useState } from "react";
import { Link, NavLink } from "react-router";

import type { TopicSummary } from "@/api/types";
import { errorMessage } from "@/api/errors";
import { paths } from "@/app/paths";
import { buttonVariants, focusRing } from "@/components/ui/variants";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Spinner } from "@/components/ui/Spinner";
import { EmptyState, Skeleton } from "@/components/ui/Status";
import { useTopics } from "@/features/topics/api";
import { TopicActionsMenu } from "@/features/topics/TopicActionsMenu";
import { isBusy, matchesSearch } from "@/features/topics/topicRules";
import { cn } from "@/lib/cn";

export function TopicSidebar({ onNavigate }: { onNavigate?: () => void }) {
  const topics = useTopics();
  const [query, setQuery] = useState("");
  const deferred = useDeferredValue(query);

  const list = topics.data ?? [];
  const shown = deferred.trim() ? list.filter((t) => matchesSearch(t.title, deferred)) : list;

  return (
    <nav aria-label="Topics" className="flex h-full flex-col gap-3 bg-surface-muted p-3">
      <Link
        to={paths.newTopic()}
        onClick={onNavigate}
        className={buttonVariants({ variant: "primary", className: "justify-start" })}
      >
        <Plus className="size-4" aria-hidden />
        New topic
      </Link>
      <div className="relative">
        <Search
          className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-text-muted"
          aria-hidden
        />
        <Input
          type="search"
          aria-label="Search topics"
          placeholder="Search topics"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          className="pl-8"
        />
      </div>
      <div className="-mx-1 min-h-0 flex-1 overflow-y-auto px-1">
        {topics.isPending ? (
          <div className="flex flex-col gap-2" aria-hidden>
            <Skeleton className="h-8" />
            <Skeleton className="h-8" />
            <Skeleton className="h-8" />
          </div>
        ) : topics.isError ? (
          <EmptyState
            title="Topics could not be loaded"
            text={errorMessage(topics.error)}
            action={
              <Button variant="secondary" size="sm" onClick={() => void topics.refetch()}>
                Try again
              </Button>
            }
          />
        ) : list.length === 0 ? (
          <EmptyState title="No topics yet" text="Start with New topic." />
        ) : shown.length === 0 ? (
          <EmptyState title="No matching topics" />
        ) : (
          <TopicList topics={shown} onNavigate={onNavigate} />
        )}
      </div>
    </nav>
  );
}

export function TopicList({
  topics,
  onNavigate,
}: {
  topics: TopicSummary[];
  onNavigate?: () => void;
}) {
  return (
    <ul className="flex flex-col gap-0.5">
      {topics.map((t) => (
        <TopicListItem key={t.id} topic={t} onNavigate={onNavigate} />
      ))}
    </ul>
  );
}

export function TopicListItem({
  topic,
  onNavigate,
}: {
  topic: TopicSummary;
  onNavigate?: () => void;
}) {
  const busy = isBusy(topic);
  return (
    <li className="group flex items-center gap-1">
      <NavLink
        to={paths.topic(topic.id)}
        onClick={onNavigate}
        className={({ isActive }) =>
          cn(
            "flex min-w-0 flex-1 items-center gap-2 rounded-md px-2 py-1.5 text-sm",
            isActive
              ? "bg-surface font-medium text-text shadow-panel"
              : "text-text hover:bg-surface",
            focusRing,
          )
        }
      >
        <span className="truncate">{topic.title}</span>
        {topic.status === "failed" && !busy && (
          <span className="shrink-0 text-xs text-danger">Failed</span>
        )}
        {busy && <Spinner size="sm" label={`${topic.title}: generating`} className="shrink-0" />}
      </NavLink>
      <TopicActionsMenu topic={topic} />
    </li>
  );
}
