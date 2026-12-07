// US-43 / US-44: save, replace or remove the API key. The backend verifies a key before saving
// it and refuses a rejected one with the reason; the full key is never shown again, only the
// provider and its last 4 characters.
import { useState, type FormEvent } from "react";

import { errorMessage } from "@/api/errors";
import type { Settings } from "@/api/types";
import { Button } from "@/components/ui/Button";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { Field } from "@/components/ui/Field";
import { Input } from "@/components/ui/Input";
import { Panel } from "@/components/ui/Panel";
import { Select } from "@/components/ui/Select";
import { useDeleteApiKey, useSaveApiKey } from "@/features/account/api";

export function ApiKeyCard({ settings }: { settings: Settings }) {
  const save = useSaveApiKey();
  const remove = useDeleteApiKey();
  const providers = settings.providers;
  const [provider, setProvider] = useState(settings.key?.provider ?? providers[0]?.id ?? "");
  const [key, setKey] = useState("");
  const [replacing, setReplacing] = useState(false);
  const [confirmRemove, setConfirmRemove] = useState(false);

  const saved = settings.key;
  const label = (id: string) => providers.find((p) => p.id === id)?.label ?? id;
  const showForm = !saved || replacing;

  const submit = (e: FormEvent) => {
    e.preventDefault();
    save.mutate(
      { provider, key: key.trim() },
      {
        onSuccess: () => {
          setKey("");
          setReplacing(false);
        },
      },
    );
  };

  return (
    <Panel id="api-key" title="API key" bodyClassName="flex flex-col gap-4">
      <p className="text-sm text-text-muted">
        Every generation is paid with your own key. Create a separate key for this app and give it a
        spending limit in your provider's settings.
      </p>
      {saved && (
        <div className="flex items-center justify-between gap-3 rounded-md bg-surface-muted px-3 py-2">
          <p className="text-sm text-text">
            {label(saved.provider)} key ending in <span className="font-mono">…{saved.last4}</span>
          </p>
          <div className="flex gap-2">
            {!replacing && (
              <Button size="sm" variant="secondary" onClick={() => setReplacing(true)}>
                Replace
              </Button>
            )}
            <Button size="sm" variant="ghost" onClick={() => setConfirmRemove(true)}>
              Remove
            </Button>
          </div>
        </div>
      )}
      {showForm && (
        <form onSubmit={submit} className="flex flex-col gap-4">
          {providers.length > 1 && (
            <Field label="Provider">
              <Select
                value={provider}
                onValueChange={setProvider}
                groups={[
                  { label: "", options: providers.map((p) => ({ value: p.id, label: p.label })) },
                ]}
              />
            </Field>
          )}
          <Field label="API key" error={save.isError ? errorMessage(save.error) : undefined}>
            <Input
              type="password"
              autoComplete="off"
              spellCheck={false}
              value={key}
              onChange={(e) => setKey(e.target.value)}
              maxLength={512}
            />
          </Field>
          <div className="flex justify-end gap-2">
            {replacing && (
              <Button
                variant="secondary"
                onClick={() => setReplacing(false)}
                disabled={save.isPending}
              >
                Cancel
              </Button>
            )}
            <Button type="submit" loading={save.isPending} disabled={!key.trim() || !provider}>
              {saved ? "Check and replace" : "Check and save"}
            </Button>
          </div>
        </form>
      )}
      <ConfirmDialog
        open={confirmRemove}
        onOpenChange={setConfirmRemove}
        title="Remove your API key?"
        description="The key is deleted from the server. Nothing can be generated until you add a key again."
        confirmLabel="Remove key"
        tone="danger"
        onConfirm={() => remove.mutateAsync()}
      />
    </Panel>
  );
}
