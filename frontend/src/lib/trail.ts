// The breadcrumb trail (frontend.md F3, US-17) lives in the router's `location.state`, so Back,
// Forward and reload give the right trail with no code. It is the chain of topics the learner
// came through ({id, title}[], oldest first); the current topic is not in it. Without a trail
// (a sidebar click, a bookmark) the topic's `lineage` from the backend is the fallback.
// In lib/, because both `topics` (the breadcrumb) and `prerequisites` (opening one) use it.
import { useCallback } from "react";
import { useLocation, useNavigate } from "react-router";

import type { IdTitle } from "@/api/types";

export interface TrailState {
  trail?: IdTitle[];
}

function isTrail(value: unknown): value is IdTitle[] {
  return (
    Array.isArray(value) &&
    value.every((v) => typeof v === "object" && v !== null && typeof (v as IdTitle).id === "number")
  );
}

/** The trail of this history entry, or null when there is none. */
export function useTrailState(): IdTitle[] | null {
  const state = useLocation().state as TrailState | null;
  return state && isTrail(state.trail) ? state.trail : null;
}

/** The trail to show for a topic: the history entry's, else the backend's lineage. */
export function useTrail(lineage: IdTitle[] | undefined): IdTitle[] {
  return useTrailState() ?? lineage ?? [];
}

/**
 * Navigate deeper: the new entry's trail is this one's plus `current` (the topic being left).
 * A trail that already holds the target is cut there, so going back up never makes a loop.
 */
export function useNavigateWithTrail() {
  const navigate = useNavigate();
  const here = useTrailState();
  return useCallback(
    (to: string, current: IdTitle | null, targetId?: number) => {
      let trail = [...(here ?? []), ...(current ? [current] : [])];
      if (targetId !== undefined) {
        const at = trail.findIndex((t) => t.id === targetId);
        if (at >= 0) trail = trail.slice(0, at);
      }
      void navigate(to, { state: trailState(trail) });
    },
    [navigate, here],
  );
}

/** The `state` that gives a history entry this trail. */
export function trailState(trail: IdTitle[]): TrailState {
  return { trail };
}

/** Keep the current entry's trail when moving on (e.g. /topics/new → the created topic). */
export function useCarryTrail(): TrailState {
  const here = useTrailState();
  return here ? trailState(here) : {};
}
