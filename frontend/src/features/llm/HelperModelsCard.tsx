// US-46: the models of the helper tasks. Lives in `llm` (not `account`) because it is two
// ModelSelects; `llm` uses `account`'s settings, so the dependency runs one way only.
import type { Settings } from "@/api/types";
import { Field } from "@/components/ui/Field";
import { Panel } from "@/components/ui/Panel";
import { useUpdateSettings } from "@/features/account";
import { DEFAULT_MODEL } from "@/features/llm/models";
import { ModelSelect } from "@/features/llm/ModelSelect";
import { useModels } from "@/features/llm/api";

export function HelperModelsCard({ settings }: { settings: Settings }) {
  const update = useUpdateSettings();
  const models = useModels(settings.key !== null);
  const label = (id: string | null) =>
    id ? (models.data?.models.find((m) => m.id === id)?.label ?? id) : "none";

  const choose = (field: "small_tasks_model" | "checking_model") => (value: string) =>
    update.mutate({ [field]: value === DEFAULT_MODEL ? null : value });

  return (
    <Panel title="Models for helper tasks" bodyClassName="flex flex-col gap-4">
      <Field
        label="Small tasks"
        hint="Checking your topic, finding prerequisites, the Q&A concept check, suggestions."
      >
        <ModelSelect
          value={settings.small_tasks_model ?? DEFAULT_MODEL}
          onValueChange={choose("small_tasks_model")}
          allowDefault={{ label: `Default (${label(settings.small_tasks_default)})` }}
        />
      </Field>
      <Field label="Checking and grading" hint="Checking test questions and grading your answers.">
        <ModelSelect
          value={settings.checking_model ?? DEFAULT_MODEL}
          onValueChange={choose("checking_model")}
          allowDefault={{ label: `Default (${label(settings.checking_default)})` }}
        />
      </Field>
    </Panel>
  );
}
