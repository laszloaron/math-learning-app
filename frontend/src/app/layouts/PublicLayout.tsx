import { Outlet } from "react-router";

/** Login, register and "not found": one centred card, no app chrome (frontend.md §2). */
export function PublicLayout() {
  return (
    <main className="grid min-h-screen place-items-center bg-surface-muted p-4 text-text">
      <div className="flex w-full max-w-sm flex-col gap-6">
        <p className="text-center text-lg font-semibold">Math Learning App</p>
        <div className="rounded-lg border border-border bg-surface p-6 shadow-panel">
          <Outlet />
        </div>
      </div>
    </main>
  );
}
