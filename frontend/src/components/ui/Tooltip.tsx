import { Tooltip as T } from "radix-ui";
import type { ReactNode } from "react";

import { focusRing } from "@/components/ui/variants";
import { cn } from "@/lib/cn";

export const TooltipProvider = T.Provider;

/**
 * A hint on hover and focus, on a span around the child.
 *
 * - The element tree is the same with and without a hint. Otherwise a button that gets or loses
 *   its hint (an LLM button becoming enabled) would be replaced by a new element and lose focus.
 * - A disabled button gets no pointer events and no focus, so while there is a hint the span
 *   is focusable and the hint also shows for disabled buttons (US-39). `focusable={false}` is
 *   for an enabled child (IconButton): the keyboard then stops once, on the button, and its
 *   focus still opens the hint (focus events bubble to the span).
 */
export function Tooltip({
  content,
  children,
  side = "top",
  focusable = true,
}: {
  content: ReactNode;
  children: ReactNode;
  side?: "top" | "bottom" | "left" | "right";
  focusable?: boolean;
}) {
  const hint = Boolean(content);
  return (
    <T.Root delayDuration={300} open={hint ? undefined : false}>
      <T.Trigger asChild>
        <span
          tabIndex={hint && focusable ? 0 : undefined}
          className={cn("inline-flex rounded-md", focusRing)}
        >
          {children}
        </span>
      </T.Trigger>
      {hint && (
        <T.Portal>
          <T.Content
            side={side}
            sideOffset={6}
            className={cn(
              "z-50 max-w-72 rounded-sm bg-text px-2 py-1 text-xs text-text-inverted",
              "shadow-popover",
            )}
          >
            {content}
          </T.Content>
        </T.Portal>
      )}
    </T.Root>
  );
}
