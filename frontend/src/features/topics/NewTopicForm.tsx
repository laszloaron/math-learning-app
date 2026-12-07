// The new topic config (frontend.md §6.3, US-07–US-11). The topic check (stage 0) runs inside
// `POST /api/topics`: a vague topic answers 422 `needs_clarification`, shown as a
// ClarificationBox; nothing is created and the input stays (US-09, US-38).
import { useState } from "react";
import { useNavigate } from "react-router";

import { errorMessage, isApiError } from "@/api/errors";
import { paths } from "@/app/paths";
import { ChipButton } from "@/components/ChipButton";
import { ConfigForm } from "@/components/ConfigForm";
import { PromptField } from "@/components/PromptField";
import { MAX_PROMPT, MAX_TOPIC, promptOrNull } from "@/components/prompt";
import { Field } from "@/components/ui/Field";
import { Input } from "@/components/ui/Input";
import { SegmentedControl } from "@/components/ui/SegmentedControl";
import { Spinner } from "@/components/ui/Spinner";
import { Tooltip } from "@/components/ui/Tooltip";
import type { DetailLevel } from "@/api/types";
import { LlmGatedButton, ModelSelect, useLlmStatus } from "@/features/llm";
import { useCreateTopic, useSuggestions, useTopics } from "@/features/topics/api";
import { activeVideoTopic, DETAIL_LEVELS } from "@/features/topics/topicRules";
import { EMPTY_VIDEO_CONFIG, VideoConfigForm, type VideoConfig } from "@/features/video";
import { useCarryTrail } from "@/lib/trail";

export interface NewTopicPrefill {
  title: string;
  fromPrerequisite: number | null;
  fromConcept: number | null;
}

export function NewTopicForm({ prefill }: { prefill: NewTopicPrefill }) {
  const create = useCreateTopic();
  const navigate = useNavigate();
  const carry = useCarryTrail();
  const topics = useTopics();
  const activeVideo = activeVideoTopic(topics.data);

  const [topic, setTopic] = useState(prefill.title);
  const [detail, setDetail] = useState<DetailLevel | undefined>(undefined);
  const [prompt, setPrompt] = useState("");
  const [model, setModel] = useState<string | undefined>(undefined);
  const [withVideo, setWithVideo] = useState(false);
  const [video, setVideo] = useState<VideoConfig>(EMPTY_VIDEO_CONFIG);

  const clarification = isApiError(create.error, "needs_clarification") ? create.error : null;
  const formError = create.error && !clarification ? errorMessage(create.error) : null;

  // US-10: Generate stays disabled until every required field is filled. The reason is its tooltip.
  const missing = !topic.trim()
    ? "Enter a topic."
    : !detail
      ? "Choose a detail level."
      : !model
        ? "Choose a model."
        : prompt.length > MAX_PROMPT || video.prompt.length > MAX_PROMPT
          ? `A prompt can have at most ${MAX_PROMPT} characters.`
          : withVideo && !video.model
            ? "Choose a video model."
            : null;

  const fillTopic = (value: string) => {
    setTopic(value);
    create.reset(); // the clarification was about the old text
  };

  const submit = () => {
    if (missing || !detail || !model || create.isPending) return;
    create.mutate(
      {
        topic: topic.trim(),
        detail_level: detail,
        user_prompt: promptOrNull(prompt),
        model,
        from_prerequisite_id: prefill.fromPrerequisite,
        from_chat_concept_id: prefill.fromConcept,
        video:
          withVideo && video.model
            ? { prompt: promptOrNull(video.prompt), model: video.model }
            : null,
      },
      // The trail of the topic the learner came from stays (a prerequisite click, US-17).
      { onSuccess: (created) => void navigate(paths.topic(created.id), { state: carry }) },
    );
  };

  return (
    <ConfigForm
      onSubmit={submit}
      error={formError}
      fields={
        <>
          <Field label="Topic">
            <Input
              value={topic}
              onChange={(e) => fillTopic(e.target.value)}
              placeholder="e.g. Eigenvectors"
              autoFocus
              maxLength={MAX_TOPIC}
            />
          </Field>
          {clarification ? (
            <ClarificationBox
              question={clarification.question ?? clarification.message}
              suggestions={clarification.suggestions}
              onPick={fillTopic}
            />
          ) : (
            <SuggestionChips onPick={fillTopic} />
          )}
          <Field label="Detail level">
            <SegmentedControl
              options={[...DETAIL_LEVELS]}
              value={detail}
              onValueChange={setDetail}
            />
          </Field>
          <PromptField
            value={prompt}
            onChange={setPrompt}
            placeholder="e.g. Focus on the geometric meaning."
          />
          <VideoToggle
            checked={withVideo}
            onCheckedChange={setWithVideo}
            blockedBy={activeVideo?.title ?? null}
          />
          {withVideo && <VideoConfigForm value={video} onChange={setVideo} />}
        </>
      }
      model={
        <Field label="Model">
          <ModelSelect panel="explanation" value={model} onValueChange={setModel} />
        </Field>
      }
      submit={
        <LlmGatedButton type="submit" loading={create.isPending} disabledReason={missing}>
          Generate
        </LlmGatedButton>
      }
    />
  );
}

/**
 * US-11: a video can be asked for at setup only while no other video of the learner is queued
 * or generating (US-21). The tooltip names that topic.
 */
function VideoToggle({
  checked,
  onCheckedChange,
  blockedBy,
}: {
  checked: boolean;
  onCheckedChange: (checked: boolean) => void;
  blockedBy: string | null;
}) {
  const blocked = blockedBy !== null && !checked;
  return (
    <Tooltip content={blocked ? `A video is already in progress for “${blockedBy}”.` : null}>
      <label className="inline-flex w-fit items-center gap-2 text-sm">
        <input
          type="checkbox"
          className="size-4 accent-primary"
          checked={checked}
          disabled={blocked}
          onChange={(e) => onCheckedChange(e.target.checked)}
        />
        Add a video
        <span className="text-text-muted">(starts once the explanation is shown)</span>
      </label>
    </Tooltip>
  );
}

/**
 * US-08: ideas for the next topic. An LLM call on the learner's key, so only while connected,
 * and once per page load (`useSuggestions`). A failure just hides them: they are optional.
 */
function SuggestionChips({ onPick }: { onPick: (title: string) => void }) {
  const status = useLlmStatus();
  const suggestions = useSuggestions(status.data === "connected");
  if (suggestions.isFetching && !suggestions.data) {
    return (
      <div className="flex items-center gap-2 text-sm text-text-muted">
        <Spinner size="sm" label="Loading suggestions" />
        Loading suggestions…
      </div>
    );
  }
  if (!suggestions.data?.length) return null;
  return (
    <div className="flex flex-col gap-2">
      <p className="text-sm text-text-muted">Suggestions</p>
      <ul className="flex flex-wrap gap-2">
        {suggestions.data.map((title) => (
          <li key={title}>
            <ChipButton state="action" onClick={() => onPick(title)}>
              {title}
            </ChipButton>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** US-09: the topic check's question and narrower topics; a click fills the field. */
export function ClarificationBox({
  question,
  suggestions,
  onPick,
}: {
  question: string;
  suggestions: string[];
  onPick: (title: string) => void;
}) {
  return (
    <div role="alert" className="flex flex-col gap-3 rounded-md bg-info-soft p-4">
      <p className="text-sm">{question}</p>
      {suggestions.length > 0 && (
        <ul className="flex flex-wrap gap-2">
          {suggestions.map((title) => (
            <li key={title}>
              <ChipButton state="action" onClick={() => onPick(title)}>
                {title}
              </ChipButton>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
