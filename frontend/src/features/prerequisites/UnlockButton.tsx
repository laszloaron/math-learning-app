import { Button } from "@/components/ui/Button";
import { useUnlockTopic } from "@/features/prerequisites/api";

/** US-16: "I have learnt everything…". Shown only under the prerequisites of a locked topic. */
export function UnlockButton({ topicId }: { topicId: number }) {
  const unlock = useUnlockTopic();
  return (
    <Button
      variant="secondary"
      loading={unlock.isPending}
      onClick={() => unlock.mutate(topicId)}
      className="self-start"
    >
      I have learnt everything to understand the current topic
    </Button>
  );
}
