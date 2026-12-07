// Small pure rules of the topic UI, kept out of the component files (fast refresh).
import type { TopicSummary } from "@/api/types";

/** US-03: a topic is busy while any of its generations runs (the backend's flags). */
export function isBusy(t: TopicSummary): boolean {
  return t.explanation_busy || t.video_busy || t.test_busy;
}

/** Case- and accent-insensitive "contains" (US-04). */
export function matchesSearch(title: string, query: string): boolean {
  const fold = (s: string) =>
    s
      .normalize("NFD")
      .replace(/\p{Diacritic}/gu, "")
      .toLowerCase();
  return fold(title).includes(fold(query.trim()));
}

/**
 * US-21: one video per learner. The topic whose video is queued or generating, if any; while
 * there is one, *Generate new* and the *Add video* toggle are disabled everywhere.
 */
export function activeVideoTopic(topics: TopicSummary[] | undefined): TopicSummary | null {
  return topics?.find((t) => t.video_active) ?? null;
}

export const DETAIL_LEVELS = [
  { value: "refresh", label: "Refresh" },
  { value: "from_the_beginning", label: "From the beginning" },
] as const;
