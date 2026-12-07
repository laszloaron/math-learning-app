// The one SSE connection (frontend.md §8, architecture.md D11), inside the authenticated tree.
// It owns the app-side effects of events: leaving a deleted topic, closing its pinned practice
// test, and the "video ready" toast (US-20).
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { Link, matchPath, useLocation, useNavigate } from "react-router";

import type { TopicSummary, Video } from "@/api/types";
import { paths } from "@/app/paths";
import { useUiStore } from "@/app/uiStore";
import { toast } from "@/components/ui/toastStore";
import { fetchVideos } from "@/features/video";
import { applyPlan, openEventStream, planEvent, type EventEffects } from "@/lib/events";
import { qk } from "@/lib/queryKeys";

export function EventStream() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const location = useLocation();

  // The handlers read the latest location through a ref; the stream itself opens once.
  const pathname = useRef(location.pathname);
  useEffect(() => {
    pathname.current = location.pathname;
  }, [location.pathname]);

  useEffect(() => {
    const effects: EventEffects = {
      onTopicDeleted: (topicId) => {
        const { practiceTest, closePracticeTest, clearAsk } = useUiStore.getState();
        if (practiceTest?.topicId === topicId) closePracticeTest();
        clearAsk(topicId);
        const open =
          matchPath("/topics/:topicId/*", pathname.current) ??
          matchPath("/topics/:topicId", pathname.current);
        if (open?.params.topicId === String(topicId)) {
          navigate(paths.newTopic(), { replace: true });
          toast({ title: "This topic was deleted." });
        }
      },
      onVideoReady: (video: Video) => {
        const topics = queryClient.getQueryData<TopicSummary[]>(qk.topics.list());
        const title = topics?.find((t) => t.id === video.topic_id)?.title;
        toast({
          title: title ? `Your video on ${title} is ready.` : "Your video is ready.",
          tone: "success",
          action: (
            <Link
              className="text-sm font-medium text-primary underline"
              to={paths.topic(video.topic_id)}
            >
              Open the topic
            </Link>
          ),
        });
      },
    };
    return openEventStream(queryClient, {
      onEvent: (event) => void applyPlan(planEvent(event), queryClient, effects, fetchVideos),
      // A hard close may mean the session expired: re-check it (a 401 → the guard → /login).
      onClosed: () => void queryClient.invalidateQueries({ queryKey: qk.me }),
    });
  }, [queryClient, navigate]);

  return null;
}
