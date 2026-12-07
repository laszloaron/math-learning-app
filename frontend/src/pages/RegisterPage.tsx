import { useSearchParams } from "react-router";

import { RegisterForm } from "@/features/auth";
import { useDocumentTitle } from "@/lib/hooks/useDocumentTitle";

/** /register?invite=… (US-40). */
export function RegisterPage() {
  useDocumentTitle("Create account");
  const [search] = useSearchParams();
  return <RegisterForm invite={search.get("invite") ?? ""} />;
}
