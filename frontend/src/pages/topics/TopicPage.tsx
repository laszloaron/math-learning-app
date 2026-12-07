import { Link, useParams } from "react-router";

import { errorMessage, isApiError } from "@/api/errors";
import { paths } from "@/app/paths";
import { Button } from "@/components/ui/Button";
import { EmptyState, Skeleton } from "@/components/ui/Status";
import { buttonVariants } from "@/components/ui/variants";
import { AskButton } from "@/features/chat";
import { TestMenu } from "@/features/tests";
import { VideoMenu } from "@/features/video";
import {
  activeVideoTopic,
  ExplanationSection,
  TopicHeader,
  useTopic,
  useTopics,
} from "@/features/topics";
import { useDocumentTitle } from "@/lib/hooks/useDocumentTitle";

/** /topics/:topicId (US-12–US-25, US-32). */
export function TopicPage() {
  const id = Number(useParams().topicId);
  const topic = useTopic(id);
  const active = activeVideoTopic(useTopics().data);
  useDocumentTitle(topic.data?.title ?? "Topic");

  if (!Number.isInteger(id) || id <= 0 || isApiError(topic.error, "not_found")) {
    return (
      <EmptyState
        title="Topic not found"
        text="It may have been deleted."
        action={
          <Link to={paths.newTopic()} className={buttonVariants({ variant: "secondary" })}>
            New topic
          </Link>
        }
      />
    );
  }
  if (topic.isPending) {
    return (
      <div className="mx-auto flex w-full max-w-prose flex-col gap-4 p-6" aria-busy>
        <Skeleton className="h-8 w-2/3" />
        <Skeleton className="h-6 w-1/2" />
        <Skeleton className="h-40 w-full" />
      </div>
    );
  }
  if (topic.isError) {
    return (
      <EmptyState
        title="The topic could not be loaded"
        text={errorMessage(topic.error)}
        action={
          <Button variant="secondary" onClick={() => void topic.refetch()}>
            Try again
          </Button>
        }
      />
    );
  }

  const t = topic.data;
  return (
    <div className="mx-auto flex w-full max-w-prose flex-col gap-6 p-6">
      <TopicHeader
        topic={{ id: t.id, title: t.title }}
        lineage={t.lineage}
        actions={
          <>
            <VideoMenu
              topic={{ id: t.id, title: t.title }}
              unlocked={t.explanation_unlocked}
              busy={t.video_busy}
              blockedBy={active?.title ?? null}
            />
            <TestMenu topicId={t.id} unlocked={t.explanation_unlocked} busy={t.test_busy} />
            <AskButton topicId={t.id} unlocked={t.explanation_unlocked} />
          </>
        }
      />
      <ExplanationSection topic={t} />
    </div>
  );
}
