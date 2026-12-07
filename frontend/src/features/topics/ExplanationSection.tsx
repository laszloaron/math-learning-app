// Prerequisites and explanation (frontend.md §6.3, US-12–US-18, US-38). The explanation and
// the prerequisites are written in one transaction when the job ends (backend.md §6.6), so
// while it runs there is nothing to show but the loading sign. `explanation_md` is null until
// the topic is unlocked: the client can't show what it doesn't get (backend.md §11).
import type { TopicDetail } from "@/api/types";
import { AsyncState } from "@/components/AsyncState";
import { MathMarkdown } from "@/components/MathMarkdown";
import { LlmGatedButton } from "@/features/llm";
import { PrerequisiteList, UnlockButton } from "@/features/prerequisites";
import { useRetryTopic } from "@/features/topics/api";

export function ExplanationSection({ topic }: { topic: TopicDetail }) {
  const retry = useRetryTopic();
  const status =
    topic.status === "failed" ? "failed" : topic.status === "generating" ? "busy" : "ready";
  const self = { id: topic.id, title: topic.title };

  return (
    <AsyncState
      status={status}
      busyText="Generating the explanation and its prerequisites…"
      error={topic.error}
      retry={
        <LlmGatedButton
          variant="secondary"
          loading={retry.isPending}
          onClick={() => retry.mutate({ id: topic.id })}
        >
          Retry
        </LlmGatedButton>
      }
    >
      <div className="flex flex-col gap-6">
        <div className="flex flex-col gap-3">
          <PrerequisiteList
            topic={self}
            prerequisites={topic.prerequisites}
            readOnly={topic.explanation_unlocked}
          />
          {!topic.explanation_unlocked && (
            <>
              <p className="text-sm text-text-muted">
                The explanation is shown once every prerequisite is learnt as a topic or marked as
                known.
              </p>
              <UnlockButton topicId={topic.id} />
            </>
          )}
        </div>
        {topic.explanation_unlocked && topic.explanation_md !== null && (
          <article className="border-t border-border pt-6">
            <MathMarkdown variant="article" text={topic.explanation_md} />
          </article>
        )}
      </div>
    </AsyncState>
  );
}
