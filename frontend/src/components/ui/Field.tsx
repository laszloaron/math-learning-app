import { cloneElement, isValidElement, useId, type ReactElement, type ReactNode } from "react";

import { cn } from "@/lib/cn";

interface FieldControlProps {
  id?: string;
  "aria-describedby"?: string;
  invalid?: boolean;
}

/**
 * Label, hint, error and an optional `n / max` counter around one control. The control gets the
 * id, `aria-describedby` and `invalid`, so screen readers read the hint and the error with it.
 */
export function Field({
  label,
  hint,
  error,
  counter,
  className,
  children,
}: {
  label: ReactNode;
  hint?: ReactNode;
  error?: ReactNode;
  counter?: { value: number; max: number };
  className?: string;
  children: ReactElement<FieldControlProps>;
}) {
  const id = useId();
  const hintId = `${id}-hint`;
  const errorId = `${id}-error`;
  const describedBy = [hint ? hintId : null, error ? errorId : null].filter(Boolean).join(" ");
  const control = isValidElement(children)
    ? cloneElement(children, {
        id,
        "aria-describedby": describedBy || undefined,
        invalid: Boolean(error) || undefined,
      })
    : children;
  const over = counter ? counter.value > counter.max : false;
  return (
    <div className={cn("flex flex-col gap-1.5", className)}>
      <div className="flex items-baseline justify-between gap-2">
        <label htmlFor={id} className="text-sm font-medium text-text">
          {label}
        </label>
        {counter && (
          <span className={cn("text-xs", over ? "text-danger" : "text-text-muted")}>
            {counter.value} / {counter.max}
          </span>
        )}
      </div>
      {control}
      {hint && !error && (
        <p id={hintId} className="text-xs text-text-muted">
          {hint}
        </p>
      )}
      {error && (
        <p id={errorId} role="alert" className="text-xs text-danger">
          {error}
        </p>
      )}
    </div>
  );
}
