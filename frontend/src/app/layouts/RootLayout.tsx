import { Outlet } from "react-router";

import { Toaster } from "@/components/ui/Toast";

/** The root route: toasts render inside the router, so their actions can be <Link>s. */
export function RootLayout() {
  return (
    <>
      <Outlet />
      <Toaster />
    </>
  );
}
