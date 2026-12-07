import { Button, type ButtonProps } from "@/components/ui/Button";
import { Tooltip } from "@/components/ui/Tooltip";
import { cn } from "@/lib/cn";

/** An icon-only button: `label` is required and is both its accessible name and its tooltip. */
export function IconButton({
  label,
  className,
  variant = "ghost",
  size = "sm",
  ...props
}: Omit<ButtonProps, "aria-label"> & { label: string }) {
  return (
    <Tooltip content={label} focusable={Boolean(props.disabled)}>
      <Button
        aria-label={label}
        variant={variant}
        size={size}
        className={cn("w-8 px-0", className)}
        {...props}
      />
    </Tooltip>
  );
}
