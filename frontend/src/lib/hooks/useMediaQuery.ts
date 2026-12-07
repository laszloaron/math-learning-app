import { useCallback, useSyncExternalStore } from "react";

/** Whether a CSS media query matches now; updates when it changes (e.g. the window is resized). */
export function useMediaQuery(query: string): boolean {
  const subscribe = useCallback(
    (onChange: () => void) => {
      const list = window.matchMedia(query);
      list.addEventListener("change", onChange);
      return () => list.removeEventListener("change", onChange);
    },
    [query],
  );
  return useSyncExternalStore(subscribe, () => window.matchMedia(query).matches);
}

/** F9: at this width and above, all three panels are columns; below, sidebar and right panel are sheets. */
export const WIDE = "(min-width: 1024px)";
