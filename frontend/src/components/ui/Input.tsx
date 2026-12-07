import { useCallback, useLayoutEffect, useRef, type ComponentProps } from "react";

import { focusRing } from "@/components/ui/variants";
import { cn } from "@/lib/cn";

const fieldBase = cn(
  "w-full rounded-md border border-border bg-surface px-3 text-sm text-text",
  "placeholder:text-text-muted disabled:opacity-50",
  focusRing,
);
const invalidClass = "border-danger";

export function Input({
  invalid = false,
  className,
  ...props
}: ComponentProps<"input"> & { invalid?: boolean }) {
  return (
    <input
      aria-invalid={invalid || undefined}
      className={cn(fieldBase, "h-10", invalid && invalidClass, className)}
      {...props}
    />
  );
}

/** Grows with its content up to `maxRows`, then scrolls. A caller's `ref` gets the element too. */
export function Textarea({
  invalid = false,
  maxRows = 12,
  className,
  value,
  ref: outerRef,
  ...props
}: ComponentProps<"textarea"> & { invalid?: boolean; maxRows?: number }) {
  const ref = useRef<HTMLTextAreaElement>(null);
  const setRef = useCallback(
    (el: HTMLTextAreaElement | null) => {
      ref.current = el;
      if (typeof outerRef === "function") outerRef(el);
      else if (outerRef) outerRef.current = el;
    },
    [outerRef],
  );
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    const line = parseFloat(getComputedStyle(el).lineHeight) || 20;
    el.style.height = `${Math.min(el.scrollHeight, line * maxRows + 16)}px`;
  }, [value, maxRows]);
  return (
    <textarea
      ref={setRef}
      rows={props.rows ?? 3}
      value={value}
      aria-invalid={invalid || undefined}
      className={cn(fieldBase, "resize-none py-2 leading-5", invalid && invalidClass, className)}
      {...props}
    />
  );
}
