import { Check, ChevronDown } from "lucide-react";
import { Select as S } from "radix-ui";
import type { ReactNode } from "react";

import { focusRing } from "@/components/ui/variants";
import { cn } from "@/lib/cn";

export interface SelectOption {
  value: string;
  label: string;
  /** Shown after the label, e.g. a "recommended" Badge. */
  badge?: ReactNode;
  disabled?: boolean;
}

export interface SelectGroup {
  label: string;
  options: SelectOption[];
}

export function Select({
  value,
  onValueChange,
  groups,
  placeholder = "Choose…",
  disabled,
  invalid,
  id,
  className,
  "aria-label": ariaLabel,
  "aria-describedby": describedBy,
}: {
  value: string | undefined;
  onValueChange: (value: string) => void;
  /** One group without a label for a flat list. */
  groups: SelectGroup[];
  placeholder?: string;
  disabled?: boolean;
  invalid?: boolean;
  id?: string;
  className?: string;
  "aria-label"?: string;
  "aria-describedby"?: string;
}) {
  return (
    <S.Root value={value} onValueChange={onValueChange} disabled={disabled}>
      <S.Trigger
        id={id}
        aria-label={ariaLabel}
        aria-describedby={describedBy}
        aria-invalid={invalid || undefined}
        className={cn(
          "inline-flex h-10 w-full items-center justify-between gap-2 rounded-md border px-3",
          "bg-surface text-left text-sm text-text disabled:opacity-50",
          invalid ? "border-danger" : "border-border",
          focusRing,
          className,
        )}
      >
        <S.Value placeholder={placeholder} />
        <S.Icon>
          <ChevronDown className="size-4 text-text-muted" aria-hidden />
        </S.Icon>
      </S.Trigger>
      <S.Portal>
        <S.Content
          position="popper"
          sideOffset={4}
          className={cn(
            "z-50 max-h-80 min-w-(--radix-select-trigger-width) overflow-hidden rounded-md",
            "border border-border bg-surface shadow-popover",
          )}
        >
          <S.Viewport className="p-1">
            {groups.map((group, index) => (
              <S.Group key={group.label || index}>
                {group.label && (
                  <S.Label className="px-2 py-1 text-xs font-medium text-text-muted">
                    {group.label}
                  </S.Label>
                )}
                {group.options.map((option) => (
                  <S.Item
                    key={option.value}
                    value={option.value}
                    disabled={option.disabled}
                    className={cn(
                      "relative flex cursor-default items-center gap-2 rounded-sm py-1.5 pr-2 pl-7",
                      "text-sm text-text outline-none select-none",
                      "data-disabled:opacity-50 data-highlighted:bg-surface-muted",
                    )}
                  >
                    <S.ItemIndicator className="absolute left-2">
                      <Check className="size-4" aria-hidden />
                    </S.ItemIndicator>
                    <S.ItemText>{option.label}</S.ItemText>
                    {option.badge}
                  </S.Item>
                ))}
              </S.Group>
            ))}
          </S.Viewport>
        </S.Content>
      </S.Portal>
    </S.Root>
  );
}
