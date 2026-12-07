import { X } from "lucide-react";
import { Toast as T } from "radix-ui";
import { useSyncExternalStore } from "react";

import { dismissToast, getToasts, subscribeToasts } from "@/components/ui/toastStore";
import { focusRing } from "@/components/ui/variants";
import { cn } from "@/lib/cn";

const tones = {
  info: "border-info",
  success: "border-success",
  error: "border-danger",
} as const;

export function Toaster() {
  const list = useSyncExternalStore(subscribeToasts, getToasts, getToasts);
  return (
    <T.Provider swipeDirection="right" duration={6000}>
      {list.map((t) => (
        <T.Root
          key={t.id}
          type={t.tone === "error" ? "foreground" : "background"}
          onOpenChange={(open) => !open && dismissToast(t.id)}
          className={cn(
            "flex items-start gap-3 rounded-md border-l-4 bg-surface p-3 shadow-popover",
            tones[t.tone ?? "info"],
          )}
        >
          <div className="flex flex-1 flex-col gap-1">
            <T.Title className="text-sm font-medium text-text">{t.title}</T.Title>
            {t.description && (
              <T.Description className="text-sm text-text-muted">{t.description}</T.Description>
            )}
            {t.action && (
              <T.Action asChild altText={t.title}>
                <span>{t.action}</span>
              </T.Action>
            )}
          </div>
          <T.Close
            aria-label="Dismiss"
            className={cn("rounded-sm text-text-muted hover:text-text", focusRing)}
          >
            <X className="size-4" aria-hidden />
          </T.Close>
        </T.Root>
      ))}
      <T.Viewport className="fixed right-4 bottom-4 z-50 flex w-96 max-w-[calc(100vw-2rem)] flex-col gap-2 outline-none" />
    </T.Provider>
  );
}
