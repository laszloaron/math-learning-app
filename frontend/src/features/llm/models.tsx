// Grouping and preselection of the model dropdown (frontend.md §6.3 `llm/`).
import type { Model, ModelPanel } from "@/api/types";
import type { SelectGroup } from "@/components/ui/Select";
import { Badge } from "@/components/ui/Status";

/** The settings' "use the default" choice (Radix Select allows no empty item value). */
export const DEFAULT_MODEL = "__default__";

const TIERS: { tier: string; label: string }[] = [
  { tier: "strong", label: "Strong" },
  { tier: "small", label: "Small (cheaper)" },
];

export function groupModels(models: Model[], panel?: ModelPanel): SelectGroup[] {
  const known = new Set(TIERS.map((t) => t.tier));
  const groups = TIERS.map(({ tier, label }) => ({
    label,
    options: models.filter((m) => m.tier === tier),
  }));
  groups.push({ label: "Other", options: models.filter((m) => !known.has(m.tier)) });
  return groups
    .filter((g) => g.options.length > 0)
    .map((g) => ({
      label: g.label,
      options: g.options.map((m) => ({
        value: m.id,
        label: m.label,
        badge:
          panel && m.recommended_for.includes(panel) ? (
            <Badge tone="info">recommended</Badge>
          ) : null,
      })),
    }));
}

/** The preselection: last choice → recommended for the panel → a strong model → the first. */
export function defaultModel(
  models: Model[],
  panel: ModelPanel | undefined,
  last: Record<string, string> | undefined,
): string | undefined {
  const ids = new Set(models.map((m) => m.id));
  const remembered = panel ? last?.[panel] : undefined;
  if (remembered && ids.has(remembered)) return remembered;
  return (
    models.find((m) => panel && m.recommended_for.includes(panel))?.id ??
    models.find((m) => m.tier === "strong")?.id ??
    models[0]?.id
  );
}
