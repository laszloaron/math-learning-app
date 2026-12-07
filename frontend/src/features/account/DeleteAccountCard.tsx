// US-45: delete the account after confirming with the password. Afterwards the session is
// gone, `me` is null, and the guard shows the login page.
import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { Field } from "@/components/ui/Field";
import { Input } from "@/components/ui/Input";
import { Panel } from "@/components/ui/Panel";
import { useDeleteAccount } from "@/features/account/api";

export function DeleteAccountCard() {
  const remove = useDeleteAccount();
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");

  const change = (next: boolean) => {
    setOpen(next);
    if (!next) setPassword("");
  };

  return (
    <Panel title="Delete account" bodyClassName="flex flex-col items-start gap-3">
      <p className="text-sm text-text-muted">
        Deletes your account, your API key and all your topics, videos, tests and questions. Running
        generations are stopped. This can't be undone.
      </p>
      <Button variant="danger" onClick={() => setOpen(true)}>
        Delete my account
      </Button>
      <ConfirmDialog
        open={open}
        onOpenChange={change}
        title="Delete your account?"
        description="Everything you created here is deleted. Enter your password to confirm."
        confirmLabel="Delete account"
        tone="danger"
        onConfirm={async () => {
          if (!password) throw new Error("Enter your password.");
          await remove.mutateAsync(password);
        }}
      >
        <Field label="Password">
          <Input
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </Field>
      </ConfirmDialog>
    </Panel>
  );
}
