// Render helpers: the real providers, the real route table in a memory router, and a fresh
// QueryClient per test (no retries, so an error shows at once).
import { QueryClient } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { createMemoryRouter, RouterProvider, type RouteObject } from "react-router";

import { Providers } from "@/app/providers";
import { createQueryClient, installSessionHandler } from "@/app/queryClient";
import { routes as appRoutes } from "@/app/router";

export function testQueryClient(): QueryClient {
  const client = createQueryClient();
  client.setDefaultOptions({
    queries: { ...client.getDefaultOptions().queries, retry: false },
  });
  installSessionHandler(client);
  return client;
}

/** Renders the app at `path` (the whole route table unless `routes` is given). */
export function renderApp(path: string, routes: RouteObject[] = appRoutes) {
  const queryClient = testQueryClient();
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  const result = render(
    <Providers queryClient={queryClient}>
      <RouterProvider router={router} />
    </Providers>,
  );
  return { ...result, router, queryClient };
}

/** A component inside the providers and a router (for components that use links or hooks). */
export function renderWithProviders(ui: ReactElement) {
  return renderApp("/", [{ path: "/", element: ui }]);
}
