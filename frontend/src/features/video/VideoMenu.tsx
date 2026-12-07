// The Video button of the topic header (US-19–US-24): every video of the topic with its state,
// *Watch* for a ready one, *Cancel generation* for the running or queued one, the error with
// *Retry* for a failed one, and *Generate new*. One video per learner (US-21): while any topic
// has `video_active`, *Generate new* is disabled with a tooltip naming that topic. The page
// passes that topic in (`blockedBy`): `topics` uses this feature, so reading the topic list here
// would be an import cycle.
import { Film } from "lucide-react";
import { useState } from "react";

import { errorMessage } from "@/api/errors";
import type { Video } from "@/api/types";
import { GenerationsMenu, type GenerationRow } from "@/components/GenerationsMenu";
import { Button } from "@/components/ui/Button";
import { Spinner } from "@/components/ui/Spinner";
import { LlmGatedButton } from "@/features/llm";
import { useCancelVideo, useRetryVideo, useVideos } from "@/features/video/api";
import { VideoConfigDialog, VideoPlayerDialog } from "@/features/video/VideoDialogs";

function videoLabel(v: Video): string {
  const when = new Date(v.created_at).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
  return v.user_prompt ? `${when} · ${v.user_prompt}` : when;
}

function duration(seconds: number | null): string {
  if (seconds === null) return "Ready";
  const s = Math.round(seconds);
  return `Ready · ${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

export function VideoMenu({
  topic,
  unlocked,
  busy,
  blockedBy,
}: {
  topic: { id: number; title: string };
  unlocked: boolean;
  /** `video_busy` of the topic (US-20). */
  busy: boolean;
  /** The title of the topic whose video is queued or generating, if any (US-21). */
  blockedBy: string | null;
}) {
  const [open, setOpen] = useState(false);
  const [configOpen, setConfigOpen] = useState(false);
  const [playing, setPlaying] = useState<Video | null>(null);
  const videos = useVideos(topic.id, open);
  const cancel = useCancelVideo(topic.id);
  const retry = useRetryVideo(topic.id);

  const generateBlocked = blockedBy ? `A video is already in progress for “${blockedBy}”.` : null;
  const rows: GenerationRow[] = (videos.data ?? []).map((v) => {
    let state: GenerationRow["state"] = null;
    let action: GenerationRow["action"] = null;
    const cancelButton = (
      <Button
        size="sm"
        variant="ghost"
        loading={cancel.isPending && cancel.variables === v.id}
        onClick={() => cancel.mutate(v.id)}
      >
        Cancel generation
      </Button>
    );
    switch (v.status) {
      case "queued":
        // Queued = waiting for the explanation to be shown (backend.md §4); this menu exists
        // only on unlocked topics, so here it is about to start.
        state = "Starts when the explanation is shown";
        action = cancelButton;
        break;
      case "generating":
        state = (
          <span className="inline-flex items-center gap-1.5">
            <Spinner size="sm" label="Generating" /> Generating…
          </span>
        );
        action = cancelButton;
        break;
      case "ready":
        state = duration(v.duration_s);
        action = (
          <Button
            size="sm"
            onClick={() => {
              setOpen(false);
              setPlaying(v);
            }}
          >
            Watch
          </Button>
        );
        break;
      case "failed":
        state = <span className="text-danger">{v.error || "The video failed."}</span>;
        action = (
          <LlmGatedButton
            size="sm"
            variant="secondary"
            disabledReason={generateBlocked}
            loading={retry.isPending && retry.variables === v.id}
            onClick={() => retry.mutate(v.id)}
          >
            Retry
          </LlmGatedButton>
        );
        break;
    }
    return { key: v.id, label: videoLabel(v), state, action };
  });

  return (
    <>
      <GenerationsMenu
        label="Video"
        icon={<Film className="size-4" aria-hidden />}
        busy={busy}
        busyLabel="A video is being generated"
        disabledReason={unlocked ? null : "Read the explanation first."}
        open={open}
        onOpenChange={setOpen}
        heading="Videos"
        rows={rows}
        loading={videos.isPending}
        error={videos.isError ? errorMessage(videos.error) : null}
        emptyText="No videos yet."
        footer={
          <LlmGatedButton
            size="sm"
            disabledReason={generateBlocked}
            onClick={() => {
              setOpen(false);
              setConfigOpen(true);
            }}
          >
            Generate new
          </LlmGatedButton>
        }
      />
      {configOpen && (
        <VideoConfigDialog topicId={topic.id} blockedBy={blockedBy} onOpenChange={setConfigOpen} />
      )}
      {playing && (
        <VideoPlayerDialog
          video={playing}
          title={`Video · ${topic.title}`}
          onOpenChange={(o) => !o && setPlaying(null)}
        />
      )}
    </>
  );
}
