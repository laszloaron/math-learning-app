// The exam's layout (frontend.md F2, US-29): no top bar, no sidebar, no right panel, so nothing
// else of the app can be used. The exam is centred.
import { Outlet } from "react-router";

export function ExamLayout() {
  return (
    <div className="min-h-screen bg-bg text-text">
      <main className="mx-auto flex w-full max-w-2xl flex-col gap-6 px-4 py-10">
        <Outlet />
      </main>
    </div>
  );
}
