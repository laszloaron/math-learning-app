import { useEffect } from "react";

const APP = "Math Learning App";

/**
 * The tab title of the page ("Eigenvectors · Math Learning App"). Screen readers announce it on
 * navigation, and it tells tabs apart (accessibility, frontend.md §9).
 */
export function useDocumentTitle(title: string | null | undefined): void {
  useEffect(() => {
    document.title = title ? `${title} · ${APP}` : APP;
  }, [title]);
}
