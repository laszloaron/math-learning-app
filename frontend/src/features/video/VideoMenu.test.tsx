// US-21: *Cancel generation* in the Video menu sends the cancel call for the running video.
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import type { Video } from "@/api/types";
import { VideoMenu } from "@/features/video/VideoMenu";
import { renderWithProviders } from "@/test/render";
import { http, server } from "@/test/server";

const GENERATING: Video = {
  id: 9,
  topic_id: 3,
  status: "generating",
  user_prompt: null,
  model: "gpt-5",
  duration_s: null,
  created_at: "2026-12-07T10:00:00Z",
  error: null,
  url: null,
  subtitles_url: null,
};

test("Cancel generation posts the cancel of that video", async () => {
  const cancelled = vi.fn();
  server.use(
    http.get("/api/topics/{topic_id}/videos", ({ response }) => response(200).json([GENERATING])),
    http.post("/api/videos/{video_id}/cancel", ({ params, response }) => {
      cancelled(Number(params.video_id));
      return response(204).empty();
    }),
  );
  renderWithProviders(<VideoMenu topic={{ id: 3, title: "SVD" }} unlocked busy blockedBy="SVD" />);
  await userEvent.click(await screen.findByRole("button", { name: /Video/ }));
  await userEvent.click(await screen.findByRole("button", { name: "Cancel generation" }));
  await vi.waitFor(() => expect(cancelled).toHaveBeenCalledWith(9));
});
