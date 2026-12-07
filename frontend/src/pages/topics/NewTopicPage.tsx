import { useSearchParams } from "react-router";

import { NewTopicForm, type NewTopicPrefill } from "@/features/topics";
import { useDocumentTitle } from "@/lib/hooks/useDocumentTitle";

function idParam(value: string | null): number | null {
  const n = Number(value);
  return value && Number.isInteger(n) && n > 0 ? n : null;
}

/**
 * /topics/new (US-07). The query parameters prefill it (a prerequisite click, US-14, or a Q&A
 * concept, US-36), so it survives a reload. The form is keyed on them: opening another
 * prerequisite starts a fresh config, and leaving discards it (US-10).
 */
export function NewTopicPage() {
  useDocumentTitle("New topic");
  const [search] = useSearchParams();
  const prefill: NewTopicPrefill = {
    title: search.get("title") ?? "",
    fromPrerequisite: idParam(search.get("from_prerequisite")),
    fromConcept: idParam(search.get("from_concept")),
  };
  return (
    <div className="mx-auto flex w-full max-w-2xl flex-col gap-6 p-6">
      <h1 className="text-2xl font-semibold">What math concept would you like to learn today?</h1>
      <NewTopicForm key={search.toString()} prefill={prefill} />
    </div>
  );
}
