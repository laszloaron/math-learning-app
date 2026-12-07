// Every query key (frontend.md §5). The SSE mapping (lib/events.ts) and the hooks use the same
// factory, so they can't disagree. Keys under a topic start with ["topics", id]: deleting a topic
// removes all its cached data with one removeQueries.
export const qk = {
  me: ["me"] as const,
  llmStatus: ["llm", "status"] as const,
  models: ["models"] as const,
  settings: ["settings"] as const,
  topics: {
    all: ["topics"] as const,
    list: () => ["topics", "list"] as const,
    detail: (id: number) => ["topics", id] as const,
    suggestions: ["topics", "suggestions"] as const,
    deleteImpact: (id: number) => ["topics", id, "delete-impact"] as const,
  },
  videos: (topicId: number) => ["topics", topicId, "videos"] as const,
  tests: (topicId: number) => ["topics", topicId, "tests"] as const,
  test: (id: number) => ["tests", id] as const,
  result: (id: number) => ["tests", id, "result"] as const,
  chat: (topicId: number) => ["topics", topicId, "chat"] as const,
  invite: (code: string) => ["invite", code] as const,
};
