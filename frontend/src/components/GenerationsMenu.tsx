// The Video (US-22) and Test (US-25) menus have the same shape (frontend.md §6.2): a button with
// a busy sign, a popover with one row per generation (label, state, action) and a footer with
// *Generate new*. Presentational: rows and the footer button come in from the feature.
import type { ReactNode } from "react";

import { Button } from "@/components/ui/Button";
import { Popover } from "@/components/ui/Popover";
import { Spinner } from "@/components/ui/Spinner";
import { Tooltip } from "@/components/ui/Tooltip";

export interface GenerationRow {
  key: string | number;
  label: ReactNode;
  /** A Badge, a note or an error text. */
  state?: ReactNode;
  action?: ReactNode;
}

export function GenerationsMenu({
  label,
  icon,
  busy,
  busyLabel,
  disabledReason,
  open,
  onOpenChange,
  heading,
  rows,
  loading,
  error,
  emptyText,
  footer,
}: {
  label: string;
  icon?: ReactNode;
  /** A generation of this kind runs for the topic (US-03, US-20). */
  busy: boolean;
  busyLabel: string;
  /** Why the button is disabled, e.g. "Read the explanation first." */
  disabledReason?: string | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  heading: string;
  rows: GenerationRow[];
  loading?: boolean;
  error?: string | null;
  emptyText: string;
  footer: ReactNode;
}) {
  const trigger = (
    <Button
      variant="secondary"
      size="sm"
      disabled={Boolean(disabledReason)}
      aria-busy={busy || undefined}
    >
      {busy ? <Spinner size="sm" label={busyLabel} /> : icon}
      {label}
    </Button>
  );
  if (disabledReason) return <Tooltip content={disabledReason}>{trigger}</Tooltip>;
  return (
    <Popover open={open} onOpenChange={onOpenChange} trigger={trigger} className="w-96">
      <div className="flex flex-col gap-3">
        <h3 className="text-sm font-semibold text-text">{heading}</h3>
        {loading ? (
          <Spinner size="sm" label="Loading" />
        ) : error ? (
          <p className="text-sm text-danger">{error}</p>
        ) : rows.length === 0 ? (
          <p className="text-sm text-text-muted">{emptyText}</p>
        ) : (
          <ul className="-mx-1 flex max-h-72 flex-col gap-1 overflow-y-auto px-1">
            {rows.map((row) => (
              <li
                key={row.key}
                className="flex items-center gap-3 rounded-md px-2 py-1.5 odd:bg-surface-muted"
              >
                <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                  <span className="truncate text-sm text-text">{row.label}</span>
                  {row.state && <span className="text-xs text-text-muted">{row.state}</span>}
                </div>
                {row.action && <div className="shrink-0">{row.action}</div>}
              </li>
            ))}
          </ul>
        )}
        <div className="flex justify-end border-t border-border pt-3">{footer}</div>
      </div>
    </Popover>
  );
}
