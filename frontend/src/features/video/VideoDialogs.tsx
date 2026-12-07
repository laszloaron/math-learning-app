// The video config (US-19) and the player (US-22, US-23).
import { Download } from "lucide-react";
import { useState } from "react";

import { errorMessage } from "@/api/errors";
import type { Video } from "@/api/types";
import { ConfigForm } from "@/components/ConfigForm";
import { MAX_PROMPT, promptOrNull } from "@/components/prompt";
import { Dialog } from "@/components/ui/Dialog";
import { buttonVariants } from "@/components/ui/variants";
import { LlmGatedButton } from "@/features/llm";
import { useRequestVideo } from "@/features/video/api";
import { EMPTY_VIDEO_CONFIG, type VideoConfig } from "@/features/video/videoConfig";
import { VideoConfigForm } from "@/features/video/VideoConfigForm";

/** Mounted only while open, so each opening starts empty. */
export function VideoConfigDialog({
  topicId,
  blockedBy,
  onOpenChange,
}: {
  topicId: number;
  /** The topic whose video is in progress (US-21), if any. */
  blockedBy: string | null;
  onOpenChange: (open: boolean) => void;
}) {
  const request = useRequestVideo(topicId);
  const [config, setConfig] = useState<VideoConfig>(EMPTY_VIDEO_CONFIG);
  const missing = blockedBy
    ? `A video is already in progress for “${blockedBy}”.`
    : !config.model
      ? "Choose a model."
      : config.prompt.length > MAX_PROMPT
        ? `The prompt can have at most ${MAX_PROMPT} characters.`
        : null;

  const submit = () => {
    if (missing || !config.model || request.isPending) return;
    request.mutate(
      { prompt: promptOrNull(config.prompt), model: config.model },
      { onSuccess: () => onOpenChange(false) },
    );
  };

  return (
    <Dialog
      open
      onOpenChange={onOpenChange}
      title="New video"
      description="About 2 minutes, with English subtitles, based on the explanation."
    >
      <ConfigForm
        onSubmit={submit}
        error={request.error ? errorMessage(request.error) : null}
        fields={<VideoConfigForm value={config} onChange={setConfig} />}
        model={null}
        submit={
          <LlmGatedButton type="submit" loading={request.isPending} disabledReason={missing}>
            Generate
          </LlmGatedButton>
        }
      />
    </Dialog>
  );
}

/**
 * The subtitles are burned into the video (video-pipeline.md step 5), so there is no <track>.
 * The URLs come from the backend, which checks that the video is the learner's (backend.md §3.6).
 */
export function VideoPlayerDialog({
  video,
  title,
  onOpenChange,
}: {
  video: Video;
  title: string;
  onOpenChange: (open: boolean) => void;
}) {
  if (!video.url) return null;
  return (
    <Dialog
      open
      onOpenChange={onOpenChange}
      title={title}
      size="lg"
      footer={
        <>
          {video.subtitles_url && (
            <a
              href={video.subtitles_url}
              download
              className={buttonVariants({ variant: "ghost", size: "sm" })}
            >
              <Download className="size-4" aria-hidden />
              Subtitles (.srt)
            </a>
          )}
          <a
            href={video.url}
            download
            className={buttonVariants({ variant: "secondary", size: "sm" })}
          >
            <Download className="size-4" aria-hidden />
            Download video
          </a>
        </>
      }
    >
      <video
        controls
        preload="metadata"
        src={video.url}
        className="aspect-video w-full rounded-md bg-text"
      >
        Your browser can't play this video. Download it instead.
      </video>
    </Dialog>
  );
}
