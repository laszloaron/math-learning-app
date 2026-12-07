import { Popover as P } from "radix-ui";
import type { ReactNode } from "react";

import { cn } from "@/lib/cn";

/** A small floating panel anchored to its trigger (Video/Test menus, the LLM hint). */
export function Popover({
  trigger,
  children,
  open,
  onOpenChange,
  align = "end",
  className,
}: {
  /** One element; it becomes the trigger (asChild). */
  trigger: ReactNode;
  children: ReactNode;
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  align?: "start" | "center" | "end";
  className?: string;
}) {
  return (
    <P.Root open={open} onOpenChange={onOpenChange}>
      <P.Trigger asChild>{trigger}</P.Trigger>
      <P.Portal>
        <P.Content
          align={align}
          sideOffset={6}
          className={cn(
            "z-50 w-80 rounded-md border border-border bg-surface p-3 shadow-popover",
            "outline-none",
            className,
          )}
        >
          {children}
        </P.Content>
      </P.Portal>
    </P.Root>
  );
}

export const PopoverClose = P.Close;
