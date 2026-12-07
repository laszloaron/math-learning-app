import type { ModelPanel } from "@/api/types";
import { useSettings } from "@/features/account";
import { useLlmStatus, useModels } from "@/features/llm/api";
import { defaultModel } from "@/features/llm/models";

/**
 * The model a panel would preselect (last choice → recommended → strong → first), for actions
 * that start a generation without showing a dropdown: *Explain* uses the chat's (US-31).
 */
export function useDefaultModel(panel: ModelPanel): string | undefined {
  const status = useLlmStatus();
  const hasKey = status.data !== undefined && status.data !== "no_key";
  const models = useModels(hasKey);
  const settings = useSettings();
  if (!models.data || !settings.data) return undefined;
  return defaultModel(models.data.models, panel, settings.data.last_models);
}
