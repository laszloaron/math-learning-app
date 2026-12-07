// A pill (frontend.md §6.2): prerequisites (4 states), suggestions, clarification suggestions,
// Q&A concepts. `action` is a button, `link` a link (the caller passes `href` + `onNavigate` or a
// router link via `asLink`), `label` and `disabled` are plain text. The state is shown by shape
// and an icon too, never by colour alone.
import { Check, CornerDownRight } from "lucide-react";
import type { ReactNode } from "react";

import { focusRing } from "@/components/ui/variants";
import { cn } from "@/lib/cn";

export type ChipState = "action" | "link" | "label" | "disabled";

const base = "inline-flex max-w-full items-center gap-1.5 rounded-full px-3 py-1 text-sm";
const styles: Record<ChipState, string> = {
  action: cn(base, "border border-primary text-primary hover:bg-info-soft", focusRing),
  link: cn(
    base,
    "border border-border bg-surface-muted text-text underline-offset-2 hover:underline",
    focusRing,
  ),
  label: cn(base, "border border-dashed border-border text-text-muted"),
  disabled: cn(base, "border border-border text-text-muted opacity-60"),
};

export function ChipButton({
  state,
  children,
  onClick,
  link,
  note,
  title,
  loading,
}: {
  state: ChipState;
  children: ReactNode;
  onClick?: () => void;
  /** For `link`: the rendered link element's content wrapper (e.g. a router <Link>). */
  link?: (props: { className: string; children: ReactNode }) => ReactNode;
  /** A short text after the chip, e.g. "The linked topic was deleted." */
  note?: string;
  title?: string;
  loading?: boolean;
}) {
  const content = (
    <>
      {state === "link" && <CornerDownRight className="size-3.5 shrink-0" aria-hidden />}
      {state === "label" && <Check className="size-3.5 shrink-0" aria-hidden />}
      <span className="truncate">{children}</span>
    </>
  );
  let chip: ReactNode;
  if (state === "action") {
    chip = (
      <button
        type="button"
        className={styles.action}
        onClick={onClick}
        title={title}
        disabled={loading}
        aria-busy={loading || undefined}
      >
        {content}
      </button>
    );
  } else if (state === "link" && link) {
    chip = link({ className: styles.link, children: content });
  } else {
    chip = (
      <span
        className={styles[state]}
        title={title}
        aria-disabled={state === "disabled" || undefined}
      >
        {content}
      </span>
    );
  }
  return (
    <span className="inline-flex max-w-full flex-wrap items-center gap-2">
      {chip}
      {note && <span className="text-xs text-text-muted">{note}</span>}
    </span>
  );
}
