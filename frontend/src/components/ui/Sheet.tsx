import { Dialog as D } from "radix-ui";
import type { ReactNode } from "react";

import { overlayClass } from "@/components/ui/Dialog";
import { cn } from "@/lib/cn";

/** A panel sliding over the content from one side (sidebar and right panel below 1024 px, F9). */
export function Sheet({
  open,
  onOpenChange,
  side,
  title,
  children,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  side: "left" | "right";
  /** Read by screen readers; not shown (the content has its own header). */
  title: string;
  children: ReactNode;
}) {
  return (
    <D.Root open={open} onOpenChange={onOpenChange}>
      <D.Portal>
        <D.Overlay className={overlayClass} />
        <D.Content
          aria-describedby={undefined}
          className={cn(
            "fixed inset-y-0 z-50 flex w-[min(26rem,90vw)] flex-col bg-surface shadow-popover",
            "outline-none",
            side === "left" ? "left-0" : "right-0",
          )}
        >
          <D.Title className="sr-only">{title}</D.Title>
          {children}
        </D.Content>
      </D.Portal>
    </D.Root>
  );
}
