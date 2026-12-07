// US-29 (frontend.md §5.2, decided 2026-12-05): while the exam runs, in-app navigation (e.g.
// *Back*) is blocked and shown as the confirmation dialog, and `beforeunload` makes the browser
// ask before a reload or a tab close. `release()` turns both off before the page itself
// navigates to the result.
import { useCallback, useEffect, useRef, useState } from "react";
import { useBlocker, type BlockerFunction } from "react-router";

export function useExamBlocker(running: boolean) {
  const released = useRef(false);
  const [releasedState, setReleasedState] = useState(false);
  const active = running && !releasedState;

  const blocker = useBlocker(
    useCallback<BlockerFunction>(
      ({ currentLocation, nextLocation }) =>
        running && !released.current && currentLocation.pathname !== nextLocation.pathname,
      [running],
    ),
  );

  useEffect(() => {
    if (!active) return;
    const ask = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = ""; // older browsers need it set
    };
    window.addEventListener("beforeunload", ask);
    return () => window.removeEventListener("beforeunload", ask);
  }, [active]);

  const release = useCallback(() => {
    released.current = true;
    setReleasedState(true);
  }, []);

  return { blocker, release };
}
