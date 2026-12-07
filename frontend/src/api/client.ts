// The typed API client (frontend.md §4, §10): openapi-fetch on the generated `paths`, with one
// middleware that throws an ApiError for every non-2xx answer. Only features/*/api.ts and
// lib/events.ts use it.
//
// 401: the session is gone. The app registers what to do (clear the cache, go to /login?next=)
// with `onUnauthorized`, because api/ is the bottom layer and can't import the router or the
// QueryClient. The auth calls are excluded: a wrong password on /auth/login is a form error,
// and a 401 on /auth/me is how the guards learn that nobody is logged in.
import createClient, { type Middleware } from "openapi-fetch";

import { ApiError, NETWORK_ERROR, toApiError } from "@/api/errors";
import type { paths } from "@/api/schema";

let unauthorized: (() => void) | null = null;

export function onUnauthorized(handler: (() => void) | null): void {
  unauthorized = handler;
}

const errors: Middleware = {
  async onResponse({ response, schemaPath }) {
    if (response.ok) return undefined;
    const error = await toApiError(response);
    if (response.status === 401 && !schemaPath.startsWith("/api/auth/")) unauthorized?.();
    throw error;
  },
  onError({ error }) {
    if (error instanceof ApiError) return error;
    if (error instanceof DOMException && error.name === "AbortError") return error;
    return new ApiError(0, NETWORK_ERROR);
  },
};

// Same origin in the browser (Caddy or the Vite proxy); jsdom needs an absolute base.
const baseUrl = typeof window === "undefined" ? "" : window.location.origin;

// `fetch` is looked up at call time: openapi-fetch would otherwise keep the `fetch` that existed
// when this module loaded, and a later wrapper (MSW in the tests) would never see the requests.
export const api = createClient<paths>({
  baseUrl,
  credentials: "same-origin",
  fetch: (request) => globalThis.fetch(request),
});
api.use(errors);

/** The body of a successful call. Errors were already thrown by the middleware. */
export function data<T>(result: { data?: T }): T {
  return result.data as T;
}
