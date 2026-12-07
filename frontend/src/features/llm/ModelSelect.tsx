// The model dropdown (frontend.md §6.3 `llm/`): the catalog models the learner's key can use,
// grouped by tier, with a "recommended" badge for the panel. With `panel` it preselects the
// learner's last choice there (`settings.last_models`, backend.md §3.0); the backend remembers a
// choice when a generation starts with it.
import { useEffect } from "react";

import type { ModelPanel } from "@/api/types";
import { Select } from "@/components/ui/Select";
import { useSettings } from "@/features/account";
import { useLlmStatus, useModels } from "@/features/llm/api";
import { DEFAULT_MODEL, defaultModel, groupModels } from "@/features/llm/models";

export function ModelSelect({
  panel,
  value,
  onValueChange,
  allowDefault,
  id,
  "aria-describedby": describedBy,
  "aria-label": ariaLabel,
}: {
  panel?: ModelPanel;
  value: string | undefined;
  onValueChange: (model: string) => void;
  /** Settings (US-46): an extra first option "Default (<model>)", value `DEFAULT_MODEL`. */
  allowDefault?: { label: string };
  id?: string;
  "aria-describedby"?: string;
  "aria-label"?: string;
}) {
  const status = useLlmStatus();
  const hasKey = status.data !== undefined && status.data !== "no_key";
  const models = useModels(hasKey);
  const settings = useSettings();
  const list = hasKey ? models.data?.models : undefined;

  // Preselect once the list is there and nothing is chosen yet (not for the settings' selects,
  // whose empty value means "the default").
  const preselect =
    !allowDefault && value === undefined && list && settings.data
      ? defaultModel(list, panel, settings.data.last_models)
      : undefined;
  useEffect(() => {
    if (preselect !== undefined) onValueChange(preselect);
  }, [preselect, onValueChange]);

  const groups = list ? groupModels(list, panel) : [];
  if (allowDefault) {
    groups.unshift({ label: "", options: [{ value: DEFAULT_MODEL, label: allowDefault.label }] });
  }

  const placeholder = !hasKey
    ? "Add your API key first"
    : models.isPending
      ? "Loading models…"
      : models.isError
        ? "Models could not be loaded"
        : "Choose a model";
  return (
    <Select
      id={id}
      aria-describedby={describedBy}
      aria-label={ariaLabel}
      value={value}
      onValueChange={onValueChange}
      groups={groups}
      placeholder={placeholder}
      disabled={!list || list.length === 0}
    />
  );
}
