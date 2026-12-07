import type { VariantProps } from "class-variance-authority";
import type { ComponentProps } from "react";

import { Spinner } from "@/components/ui/Spinner";
import { buttonVariants } from "@/components/ui/variants";
import { cn } from "@/lib/cn";

export interface ButtonProps extends ComponentProps<"button">, VariantProps<typeof buttonVariants> {
  /** Shows a spinner over the label (the width stays) and blocks clicks. */
  loading?: boolean;
}

export function Button({
  variant,
  size,
  loading = false,
  disabled,
  className,
  children,
  type = "button",
  ...props
}: ButtonProps) {
  return (
    <button
      type={type}
      className={cn(buttonVariants({ variant, size }), className)}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      {...props}
    >
      <span className={cn("inline-flex items-center gap-2", loading && "invisible")}>
        {children}
      </span>
      {loading && <Spinner size="sm" label="Working" className="absolute" />}
    </button>
  );
}
