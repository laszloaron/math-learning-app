import type { FormEvent, ReactNode } from "react";

/**
 * The layout of a config panel (frontend.md §6.2): fields, then a footer with the model select
 * and the submit button. New topic, video and test configs look and behave the same.
 */
export function ConfigForm({
  onSubmit,
  fields,
  model,
  submit,
  error,
}: {
  onSubmit: () => void;
  fields: ReactNode;
  /** The ModelSelect, inside a Field. */
  model: ReactNode;
  /** The submit button (an LlmGatedButton of type submit). */
  submit: ReactNode;
  /** A form-level error from the backend. */
  error?: string | null;
}) {
  const handle = (e: FormEvent) => {
    e.preventDefault();
    onSubmit();
  };
  return (
    <form onSubmit={handle} className="flex flex-col gap-5">
      {fields}
      {error && (
        <p role="alert" className="rounded-md bg-danger-soft px-3 py-2 text-sm text-danger">
          {error}
        </p>
      )}
      <div className="flex flex-wrap items-end justify-between gap-3 border-t border-border pt-4">
        <div className="min-w-56 flex-1">{model}</div>
        {submit}
      </div>
    </form>
  );
}
