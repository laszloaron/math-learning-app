// The logged-in layout (frontend.md §3, F9): top bar; sidebar · middle · right panel. Each
// column scrolls on its own. At ≥ 1024 px the sidebar is a column and the right panel is a
// 26rem column while it has content; below that both open as sheets from the top bar.
import { Menu, PanelRight } from "lucide-react";
import { useEffect } from "react";
import { Outlet } from "react-router";

import { RightPanel } from "@/app/layouts/RightPanel";
import { TopBar } from "@/app/layouts/TopBar";
import { useRightPanelVisible } from "@/app/layouts/useRightPanel";
import { useUiStore } from "@/app/uiStore";
import { IconButton } from "@/components/ui/IconButton";
import { Sheet } from "@/components/ui/Sheet";
import { TopicSidebar } from "@/features/topics";
import { cn } from "@/lib/cn";
import { useMediaQuery, WIDE } from "@/lib/hooks/useMediaQuery";

export function AppShell() {
  const sidebarOpen = useUiStore((s) => s.sidebarOpen);
  const setSidebarOpen = useUiStore((s) => s.setSidebarOpen);
  const rightOpen = useUiStore((s) => s.rightPanelOpen);
  const setRightOpen = useUiStore((s) => s.setRightPanelOpen);
  const rightVisible = useRightPanelVisible();
  // Each panel is mounted once: as a column when wide, as a sheet otherwise. Two copies would
  // keep two drafts and model choices.
  const wide = useMediaQuery(WIDE);
  // A sheet left open would pop up again the next time the window gets narrow.
  useEffect(() => {
    if (wide) {
      setSidebarOpen(false);
      setRightOpen(false);
    }
  }, [wide, setSidebarOpen, setRightOpen]);

  return (
    <div className="flex h-screen flex-col bg-bg text-text">
      <a
        href="#main"
        className="sr-only z-50 rounded-md bg-surface px-3 py-2 text-sm shadow-popover focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
      >
        Skip to content
      </a>
      <TopBar
        start={
          !wide && (
            <IconButton label="Topics" onClick={() => setSidebarOpen(true)}>
              <Menu className="size-4" aria-hidden />
            </IconButton>
          )
        }
        end={
          !wide &&
          rightVisible && (
            <IconButton label="Questions and tests" onClick={() => setRightOpen(true)}>
              <PanelRight className="size-4" aria-hidden />
            </IconButton>
          )
        }
      />
      <div
        className={cn(
          "grid min-h-0 flex-1",
          !wide
            ? "grid-cols-[minmax(0,1fr)]"
            : rightVisible
              ? "grid-cols-[16rem_minmax(0,1fr)_26rem]"
              : "grid-cols-[16rem_minmax(0,1fr)]",
        )}
      >
        {wide && (
          <aside className="min-h-0 border-r border-border">
            <TopicSidebar />
          </aside>
        )}
        <main id="main" tabIndex={-1} className="min-h-0 overflow-y-auto outline-none">
          <Outlet />
        </main>
        {wide && rightVisible && (
          <aside aria-label="Questions and tests" className="min-h-0 border-l border-border">
            <RightPanel />
          </aside>
        )}
      </div>
      {!wide && (
        <>
          <Sheet open={sidebarOpen} onOpenChange={setSidebarOpen} side="left" title="Topics">
            <TopicSidebar onNavigate={() => setSidebarOpen(false)} />
          </Sheet>
          <Sheet
            open={rightOpen && rightVisible}
            onOpenChange={setRightOpen}
            side="right"
            title="Questions and tests"
          >
            <RightPanel />
          </Sheet>
        </>
      )}
    </div>
  );
}
