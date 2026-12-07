import { Field } from "@/components/ui/Field";
import { Textarea } from "@/components/ui/Input";
import { MAX_PROMPT } from "@/components/prompt";

/** The optional prompt of the topic, video and test configs, with its counter. */
export function PromptField({
  value,
  onChange,
  label = "Prompt (optional)",
  placeholder,
}: {
  value: string;
  onChange: (value: string) => void;
  label?: string;
  placeholder?: string;
}) {
  return (
    <Field
      label={label}
      counter={{ value: value.length, max: MAX_PROMPT }}
      error={value.length > MAX_PROMPT ? `At most ${MAX_PROMPT} characters.` : undefined}
    >
      <Textarea
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        rows={2}
        maxRows={8}
      />
    </Field>
  );
}
