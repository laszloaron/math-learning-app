import { LoginForm } from "@/features/auth";
import { useDocumentTitle } from "@/lib/hooks/useDocumentTitle";

/** /login (US-01). No sign-up link: accounts come from invites only (US-40). */
export function LoginPage() {
  useDocumentTitle("Log in");
  return <LoginForm />;
}
