import { ChevronDown, ChevronUp } from "lucide-react";
import type { ReactNode } from "react";

import { IconButton } from "@/components/ui/IconButton";
import { cn } from "@/lib/cn";

/**
 * A titled box whose body scrolls (right-panel sections, settings cards). `collapsible` shows a
 * toggle that shrinks it to its title bar; the caller owns the state (uiStore.collapsed).
 */
export function Panel({
  title,
  actions,
  collapsed = false,
  onCollapsedChange,
  className,
  bodyClassName,
  id,
  children,
}: {
  title: ReactNode;
  actions?: ReactNode;
  collapsed?: boolean;
  onCollapsedChange?: (collapsed: boolean) => void;
  className?: string;
  bodyClassName?: string;
  id?: string;
  children: ReactNode;
}) {
  return (
    <section
      id={id}
      className={cn(
        "flex min-h-0 flex-col rounded-lg border border-border bg-surface shadow-panel",
        className,
      )}
    >
      <header className="flex items-center justify-between gap-2 border-b border-border px-4 py-2">
        <h2 className="min-w-0 truncate text-sm font-semibold text-text">{title}</h2>
        <div className="flex items-center gap-1">
          {actions}
          {onCollapsedChange && (
            <IconButton
              label={collapsed ? "Expand" : "Collapse"}
              aria-expanded={!collapsed}
              onClick={() => onCollapsedChange(!collapsed)}
            >
              {collapsed ? (
                <ChevronDown className="size-4" aria-hidden />
              ) : (
                <ChevronUp className="size-4" aria-hidden />
              )}
            </IconButton>
          )}
        </div>
      </header>
      {!collapsed && (
        <div className={cn("min-h-0 flex-1 overflow-y-auto p-4", bodyClassName)}>{children}</div>
      )}
    </section>
  );
}
