// The top bar (frontend.md §3): app name · LLM status · Settings · Log out (US-41).
import { LogOut, Settings } from "lucide-react";
import type { ReactNode } from "react";
import { Link, NavLink, useNavigate } from "react-router";

import { paths } from "@/app/paths";
import { Button } from "@/components/ui/Button";
import { buttonVariants } from "@/components/ui/variants";
import { cn } from "@/lib/cn";
import { useLogout } from "@/features/auth";
import { LlmStatusIndicator } from "@/features/llm";

/** `start` / `end`: the sheet buttons of the layout below 1024 px (F9). */
export function TopBar({ start, end }: { start?: ReactNode; end?: ReactNode }) {
  const logout = useLogout();
  const navigate = useNavigate();
  return (
    <header className="flex h-14 shrink-0 items-center gap-3 border-b border-border bg-surface px-4">
      {start}
      <Link to={paths.home()} className="text-base font-semibold text-text">
        Math Learning App
      </Link>
      <div className="ml-auto flex items-center gap-1">
        {end}
        <LlmStatusIndicator />
        <NavLink
          to={paths.settings()}
          className={({ isActive }) =>
            cn(buttonVariants({ variant: "ghost", size: "sm" }), isActive && "bg-surface-muted")
          }
        >
          <Settings className="size-4" aria-hidden />
          Settings
        </NavLink>
        <Button
          variant="ghost"
          size="sm"
          loading={logout.isPending}
          // Generations keep running on the server (US-41). The login page opens without
          // `?next=`, so the next learner on this browser doesn't land on this one's page.
          onClick={() =>
            logout.mutate(undefined, {
              onSettled: () => void navigate(paths.login(), { replace: true }),
            })
          }
        >
          <LogOut className="size-4" aria-hidden />
          Log out
        </Button>
      </div>
    </header>
  );
}
