// Every URL of the app (frontend.md §2). No hand-built URL strings in components.

export interface NewTopicParams {
  title?: string;
  fromPrerequisite?: number;
  fromConcept?: number;
}

function withQuery(path: string, query: Record<string, string | number | undefined>): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== "") params.set(key, String(value));
  }
  const search = params.toString();
  return search ? `${path}?${search}` : path;
}

export const paths = {
  home: () => "/",
  login: (next?: string) => withQuery("/login", { next }),
  register: (invite?: string) => withQuery("/register", { invite }),
  settings: (hash?: "api-key") => (hash ? `/settings#${hash}` : "/settings"),
  newTopic: (p: NewTopicParams = {}) =>
    withQuery("/topics/new", {
      title: p.title,
      from_prerequisite: p.fromPrerequisite,
      from_concept: p.fromConcept,
    }),
  topic: (id: number) => `/topics/${id}`,
  testResult: (topicId: number, testId: number) => `/topics/${topicId}/tests/${testId}/result`,
  exam: (testId: number) => `/exam/${testId}`,
};
// Media URLs are not built here: VideoOut carries `url` and `subtitles_url` from the backend.

/** `next` after login: only a path inside the app, never another origin (open redirect). */
export function safeNext(next: string | null): string {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\")) {
    return paths.home();
  }
  return next;
}
