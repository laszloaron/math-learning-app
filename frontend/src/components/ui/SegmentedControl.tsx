import { ToggleGroup } from "radix-ui";

import { focusRing } from "@/components/ui/variants";
import { cn } from "@/lib/cn";

/** One choice out of a few (detail level, mode, difficulty). `undefined`: not chosen yet. */
export function SegmentedControl<T extends string>({
  options,
  value,
  onValueChange,
  disabled,
  id,
  "aria-label": ariaLabel,
  "aria-describedby": describedBy,
}: {
  options: { value: T; label: string }[];
  value: T | undefined;
  onValueChange: (value: T) => void;
  disabled?: boolean;
  id?: string;
  "aria-label"?: string;
  "aria-describedby"?: string;
}) {
  return (
    <ToggleGroup.Root
      id={id}
      type="single"
      value={value ?? ""}
      // Radix sends "" when the active item is clicked again; a chosen value stays chosen.
      onValueChange={(next) => next && onValueChange(next as T)}
      disabled={disabled}
      aria-label={ariaLabel}
      aria-describedby={describedBy}
      className="inline-flex rounded-md border border-border bg-surface-muted p-0.5"
    >
      {options.map((option) => (
        <ToggleGroup.Item
          key={option.value}
          value={option.value}
          className={cn(
            "h-8 rounded-sm px-3 text-sm text-text-muted disabled:opacity-50",
            "data-[state=on]:bg-surface data-[state=on]:font-medium data-[state=on]:text-text",
            "data-[state=on]:shadow-panel",
            focusRing,
          )}
        >
          {option.label}
        </ToggleGroup.Item>
      ))}
    </ToggleGroup.Root>
  );
}
