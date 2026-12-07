// The fields of a video config (US-11, US-19): an optional prompt and the model. Only the
// fields: `NewTopicForm` puts them inside its own form, `VideoConfigDialog` (5.7) in a dialog.
import { PromptField } from "@/components/PromptField";
import { Field } from "@/components/ui/Field";
import { ModelSelect } from "@/features/llm";
import type { VideoConfig } from "@/features/video/videoConfig";

export function VideoConfigForm({
  value,
  onChange,
}: {
  value: VideoConfig;
  onChange: (value: VideoConfig) => void;
}) {
  return (
    <div className="flex flex-col gap-4">
      <PromptField
        label="Video prompt (optional)"
        placeholder="e.g. Show it with a 2D example."
        value={value.prompt}
        onChange={(prompt) => onChange({ ...value, prompt })}
      />
      <Field label="Video model">
        <ModelSelect
          panel="video"
          value={value.model}
          onValueChange={(model) => onChange({ ...value, model })}
        />
      </Field>
    </div>
  );
}
