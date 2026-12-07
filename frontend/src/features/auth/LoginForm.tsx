// US-01: username and password; a wrong pair gets one general message (the backend's 401 text
// doesn't say which of the two was wrong). On success the `me` query is set and PublicOnly
// redirects (to `?next=` or the start page).
import { useState, type FormEvent } from "react";

import { errorMessage } from "@/api/errors";
import { Button } from "@/components/ui/Button";
import { Field } from "@/components/ui/Field";
import { Input } from "@/components/ui/Input";
import { useLogin } from "@/features/auth/api";

export function LoginForm() {
  const login = useLogin();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");

  const submit = (e: FormEvent) => {
    e.preventDefault();
    login.mutate({ username: username.trim(), password });
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <h1 className="text-base font-semibold">Log in</h1>
      {login.isError && (
        <p role="alert" className="rounded-md bg-danger-soft px-3 py-2 text-sm text-danger">
          {errorMessage(login.error)}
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
      <Field label="Password">
        <Input
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          maxLength={256}
          required
        />
      </Field>
      <Button type="submit" loading={login.isPending} disabled={!username.trim() || !password}>
        Log in
      </Button>
    </form>
  );
}
