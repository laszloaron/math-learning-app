// US-40: create an account from an invite. The invite is checked first; an invalid one shows
// only the notice, no form. The rules (unique name, password ≥ 8) are the backend's: it answers
// 409/422 with the message, shown above the button. On success PublicOnly sends the learner to
// the settings to add their key.
import { useState, type FormEvent } from "react";

import { errorMessage } from "@/api/errors";
import { Button } from "@/components/ui/Button";
import { Field } from "@/components/ui/Field";
import { Input } from "@/components/ui/Input";
import { Spinner } from "@/components/ui/Spinner";
import { useInvite, useRegister } from "@/features/auth/api";

export const INVALID_INVITE =
  "This invitation is invalid or has already been used. Ask for a new one.";

export function InvalidInviteNotice() {
  return (
    <div role="alert" className="flex flex-col gap-2">
      <h1 className="text-base font-semibold">Invitation not valid</h1>
      <p className="text-sm text-text-muted">{INVALID_INVITE}</p>
    </div>
  );
}

export function RegisterForm({ invite }: { invite: string }) {
  const check = useInvite(invite);
  const register = useRegister();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");

  if (!invite) return <InvalidInviteNotice />;
  if (check.isPending) {
    return (
      <div className="flex justify-center py-6 text-text-muted">
        <Spinner label="Checking the invitation" />
      </div>
    );
  }
  if (check.isError) {
    return (
      <p role="alert" className="text-sm text-danger">
        {errorMessage(check.error)}
      </p>
    );
  }
  if (!check.data.valid) return <InvalidInviteNotice />;

  const submit = (e: FormEvent) => {
    e.preventDefault();
    register.mutate({ invite_code: invite, username: username.trim(), password });
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <h1 className="text-base font-semibold">Create your account</h1>
      {register.isError && (
        <p role="alert" className="rounded-md bg-danger-soft px-3 py-2 text-sm text-danger">
          {errorMessage(register.error)}
        </p>
      )}
      <Field label="Username">
        <Input
          autoComplete="username"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          maxLength={64}
          required
        />
      </Field>
      <Field label="Password" hint="At least 8 characters.">
        <Input
          type="password"
          autoComplete="new-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          maxLength={256}
          required
        />
      </Field>
      <Button type="submit" loading={register.isPending} disabled={!username.trim() || !password}>
        Create account
      </Button>
    </form>
  );
}
