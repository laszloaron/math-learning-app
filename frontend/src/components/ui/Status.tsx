import type { ReactNode } from "react";

import { cn } from "@/lib/cn";

// Small presentational status pieces. Status is never shown by colour alone (frontend.md §9):
// every one of them carries a text label.

export type Tone = "ok" | "warn" | "error" | "muted" | "info";

const dotTones: Record<Tone, string> = {
  ok: "bg-success",
  warn: "bg-warning",
  error: "bg-danger",
  muted: "bg-text-muted",
  info: "bg-info",
};

/** A coloured dot with its label (the LLM status). */
export function StatusDot({ tone, label }: { tone: Tone; label: string }) {
  return (
    <span className="inline-flex items-center gap-2 text-sm text-text">
      <span className={cn("size-2 rounded-full", dotTones[tone])} aria-hidden />
      {label}
    </span>
  );
}

const badgeTones: Record<Tone, string> = {
  ok: "bg-success-soft text-success",
  warn: "bg-warning-soft text-warning",
  error: "bg-danger-soft text-danger",
  muted: "bg-surface-muted text-text-muted",
  info: "bg-info-soft text-info",
};

export function Badge({ tone = "muted", children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-sm px-1.5 py-0.5 text-xs font-medium whitespace-nowrap",
        badgeTones[tone],
      )}
    >
      {children}
    </span>
  );
}

/** A grey placeholder block for first loads. */
export function Skeleton({ className }: { className?: string }) {
  return (
    <div
      aria-hidden
      className={cn("animate-pulse rounded-md bg-surface-muted", className ?? "h-4 w-full")}
    />
  );
}

export function EmptyState({
  title,
  text,
  action,
}: {
  title: string;
  text?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center gap-2 px-4 py-8 text-center">
      <p className="text-sm font-medium text-text">{title}</p>
      {text && <p className="text-sm text-text-muted">{text}</p>}
      {action}
    </div>
  );
}
