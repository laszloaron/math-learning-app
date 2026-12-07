// Video data hooks (frontend.md §5.1, US-19–24). The state changes in the background job; the
// SSE `video.updated` event refetches the topic's videos (lib/events.ts).
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, data } from "@/api/client";
import type { Video } from "@/api/types";
import { qk } from "@/lib/queryKeys";

/** The topic's videos; also used by the SSE mapping to spot a video that became ready. */
export async function fetchVideos(topicId: number, signal?: AbortSignal): Promise<Video[]> {
  return data(
    await api.GET("/api/topics/{topic_id}/videos", {
      params: { path: { topic_id: topicId } },
      signal,
    }),
  );
}

export function useVideos(topicId: number, enabled = true) {
  return useQuery({
    queryKey: qk.videos(topicId),
    queryFn: ({ signal }) => fetchVideos(topicId, signal),
    enabled,
  });
}

/** After any video change: its list, the busy signs and `video_active` of every topic. */
function useInvalidateVideos(topicId: number) {
  const queryClient = useQueryClient();
  return () => {
    void queryClient.invalidateQueries({ queryKey: qk.videos(topicId) });
    void queryClient.invalidateQueries({ queryKey: qk.topics.list() });
    void queryClient.invalidateQueries({ queryKey: qk.topics.detail(topicId) });
  };
}

/**
 * US-19. 409 while another video of the learner is queued or generating (US-21). The backend
 * remembers the model as the learner's last video model.
 */
export function useRequestVideo(topicId: number) {
  const queryClient = useQueryClient();
  const invalidate = useInvalidateVideos(topicId);
  return useMutation({
    mutationFn: async (body: { prompt: string | null; model: string }) =>
      data(
        await api.POST("/api/topics/{topic_id}/videos", {
          params: { path: { topic_id: topicId } },
          body,
        }),
      ),
    meta: { inline: true },
    onSuccess: () => {
      invalidate();
      void queryClient.invalidateQueries({ queryKey: qk.settings });
    },
  });
}

/** US-21: cancelling deletes the video (and what it had rendered). */
export function useCancelVideo(topicId: number) {
  const invalidate = useInvalidateVideos(topicId);
  return useMutation({
    mutationFn: async (videoId: number) => {
      await api.POST("/api/videos/{video_id}/cancel", { params: { path: { video_id: videoId } } });
    },
    onSuccess: invalidate,
  });
}

/** US-24: redoes only the failed scenes; the finished ones are kept. */
export function useRetryVideo(topicId: number) {
  const invalidate = useInvalidateVideos(topicId);
  return useMutation({
    mutationFn: async (videoId: number) =>
      data(
        await api.POST("/api/videos/{video_id}/retry", { params: { path: { video_id: videoId } } }),
      ),
    onSuccess: invalidate,
  });
}
