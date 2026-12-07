import { useEffect } from "react";
import { useLocation } from "react-router";

import { errorMessage } from "@/api/errors";
import { Skeleton } from "@/components/ui/Status";
import { ApiKeyCard, DeleteAccountCard, useSettings } from "@/features/account";
import { HelperModelsCard } from "@/features/llm";
import { useDocumentTitle } from "@/lib/hooks/useDocumentTitle";

/** /settings (US-43–46). `#api-key` scrolls to the key card (after registration, US-40). */
export function SettingsPage() {
  useDocumentTitle("Settings");
  const settings = useSettings();
  const location = useLocation();

  useEffect(() => {
    if (settings.data && location.hash) {
      document.getElementById(location.hash.slice(1))?.scrollIntoView({ block: "start" });
    }
  }, [settings.data, location.hash]);

  return (
    <div className="mx-auto flex w-full max-w-2xl flex-col gap-6 p-6">
      <h1 className="text-xl font-semibold text-text">Settings</h1>
      {settings.isPending && (
        <div className="flex flex-col gap-3">
          <Skeleton className="h-40 w-full" />
          <Skeleton className="h-32 w-full" />
        </div>
      )}
      {settings.isError && (
        <p role="alert" className="text-sm text-danger">
          {errorMessage(settings.error)}
        </p>
      )}
      {settings.data && (
        <>
          <ApiKeyCard settings={settings.data} />
          <HelperModelsCard settings={settings.data} />
          <DeleteAccountCard />
        </>
      )}
    </div>
  );
}
