import { Check } from "lucide-react";
import { Checkbox } from "radix-ui";
import { useId } from "react";

import { focusRing } from "@/components/ui/variants";
import { cn } from "@/lib/cn";

/** Several choices (question types, US-26). The caller enforces "at least one". */
export function CheckboxGroup<T extends string>({
  options,
  value,
  onValueChange,
  disabled,
  id,
  "aria-describedby": describedBy,
}: {
  options: { value: T; label: string }[];
  value: T[];
  onValueChange: (value: T[]) => void;
  disabled?: boolean;
  id?: string;
  "aria-describedby"?: string;
}) {
  const base = useId();
  const toggle = (option: T, checked: boolean) =>
    onValueChange(
      checked
        ? options.map((o) => o.value).filter((v) => v === option || value.includes(v))
        : value.filter((v) => v !== option),
    );
  return (
    <div id={id} role="group" aria-describedby={describedBy} className="flex flex-col gap-2">
      {options.map((option) => {
        const itemId = `${base}-${option.value}`;
        return (
          <div key={option.value} className="flex items-center gap-2">
            <Checkbox.Root
              id={itemId}
              checked={value.includes(option.value)}
              onCheckedChange={(checked) => toggle(option.value, checked === true)}
              disabled={disabled}
              className={cn(
                "grid size-4 place-items-center rounded-sm border border-border bg-surface",
                "data-[state=checked]:border-primary data-[state=checked]:bg-primary",
                "disabled:opacity-50",
                focusRing,
              )}
            >
              <Checkbox.Indicator>
                <Check className="size-3 text-on-primary" aria-hidden />
              </Checkbox.Indicator>
            </Checkbox.Root>
            <label htmlFor={itemId} className="text-sm text-text">
              {option.label}
            </label>
          </div>
        );
      })}
    </div>
  );
}
