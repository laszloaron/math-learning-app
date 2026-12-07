// Shared class sets of the primitives: one focus ring (frontend.md §9) and the button look,
// also used by links styled as buttons.
import { cva } from "class-variance-authority";

import { cn } from "@/lib/cn";

export const focusRing =
  "outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-1";

export const buttonVariants = cva(
  cn(
    "relative inline-flex items-center justify-center gap-2 rounded-md font-medium whitespace-nowrap",
    "transition-colors disabled:cursor-not-allowed disabled:opacity-50",
    focusRing,
  ),
  {
    variants: {
      variant: {
        primary: "bg-primary text-on-primary hover:bg-primary-hover",
        secondary: "border border-border bg-surface text-text hover:bg-surface-muted",
        ghost: "text-text hover:bg-surface-muted",
        danger: "bg-danger text-text-inverted hover:opacity-90",
      },
      size: { sm: "h-8 px-3 text-sm", md: "h-10 px-4 text-sm" },
    },
    defaultVariants: { variant: "primary", size: "md" },
  },
);
