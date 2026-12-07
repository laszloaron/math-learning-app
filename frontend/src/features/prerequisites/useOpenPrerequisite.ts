// Clicking a prerequisite (US-14, frontend.md §5.2): the backend says whether a topic with that
// name exists. If so it opens; otherwise the new-topic config opens prefilled, and starting it
// turns the prerequisite into a link (the backend links it through `from_prerequisite_id`).
import type { IdTitle } from "@/api/types";
import { paths } from "@/app/paths";
import { useOpenPrerequisiteCall } from "@/features/prerequisites/api";
import { useNavigateWithTrail } from "@/lib/trail";

export function useOpenPrerequisite(topic: IdTitle) {
  const call = useOpenPrerequisiteCall();
  const navigateWithTrail = useNavigateWithTrail();
  const open = (pid: number) =>
    call.mutate(
      { topicId: topic.id, pid },
      {
        onSuccess: (result) => {
          if (result.topic_id !== null) {
            navigateWithTrail(paths.topic(result.topic_id), topic, result.topic_id);
          } else {
            navigateWithTrail(
              paths.newTopic({
                title: result.title ?? undefined,
                fromPrerequisite: result.from_prerequisite_id ?? pid,
              }),
              topic,
            );
          }
        },
      },
    );
  return { open, pendingId: call.isPending ? call.variables.pid : null };
}
