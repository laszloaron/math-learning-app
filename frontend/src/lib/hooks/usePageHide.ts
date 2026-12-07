import { useEffect, useRef } from "react";

/**
 * Calls `callback` on `pagehide` (tab closed, reload, navigation away from the app) while
 * `enabled`. `pagehide` is the event browsers reliably fire on unload, also on mobile.
 */
export function usePageHide(callback: () => void, enabled = true): void {
  const saved = useRef(callback);
  useEffect(() => {
    saved.current = callback;
  }, [callback]);
  useEffect(() => {
    if (!enabled) return;
    const handler = () => saved.current();
    window.addEventListener("pagehide", handler);
    return () => window.removeEventListener("pagehide", handler);
  }, [enabled]);
}
