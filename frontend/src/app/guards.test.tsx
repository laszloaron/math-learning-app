// The guards (frontend.md §2): nothing of the app without a login (US-01), no login page with
// one, and the redirect targets after login (`?next=`) and registration (the key, US-40).
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse } from "msw";

import { safeNext } from "@/app/paths";
import { qk } from "@/lib/queryKeys";
import { renderApp } from "@/test/render";
import { errorBody, http, ME, server } from "@/test/server";

function loggedOut() {
  server.use(
    http.get("/api/auth/me", () =>
      HttpResponse.json(errorBody("unauthorized", "Log in."), { status: 401 }),
    ),
  );
}

test("a visitor is sent to the login page, with the page they wanted as next", async () => {
  loggedOut();
  const { router } = renderApp("/settings");
  expect(await screen.findByRole("heading", { name: "Log in" })).toBeInTheDocument();
  expect(router.state.location.pathname).toBe("/login");
  expect(router.state.location.search).toBe("?next=%2Fsettings");
});

test("after login the learner lands on next", async () => {
  loggedOut();
  server.use(http.post("/api/auth/login", ({ response }) => response(200).json(ME)));
  const { router } = renderApp("/login?next=%2Fsettings");
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText("Username"), "alice");
  await user.type(screen.getByLabelText("Password"), "correct horse");
  server.use(http.get("/api/auth/me", ({ response }) => response(200).json(ME)));
  await user.click(screen.getByRole("button", { name: "Log in" }));
  await waitFor(() => expect(router.state.location.pathname).toBe("/settings"));
});

test("a wrong login shows the backend's one general message (US-01)", async () => {
  loggedOut();
  server.use(
    http.post("/api/auth/login", () =>
      HttpResponse.json(errorBody("invalid_login", "Wrong username or password."), {
        status: 401,
      }),
    ),
  );
  renderApp("/login");
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText("Username"), "alice");
  await user.type(screen.getByLabelText("Password"), "nope");
  await user.click(screen.getByRole("button", { name: "Log in" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Wrong username or password.");
});

test("a logged-in learner who opens /login is sent into the app", async () => {
  const { router } = renderApp("/login?next=%2Fsettings");
  await waitFor(() => expect(router.state.location.pathname).toBe("/settings"));
});

test("an invalid invite shows the notice and no form (US-40)", async () => {
  loggedOut();
  server.use(
    http.get("/api/auth/invites/{code}", ({ response }) => response(200).json({ valid: false })),
  );
  renderApp("/register?invite=used-code");
  expect(
    await screen.findByText(/This invitation is invalid or has already been used/),
  ).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Create account" })).not.toBeInTheDocument();
});

test("after registration the learner is asked for the API key (US-40 → US-43)", async () => {
  loggedOut();
  server.use(
    http.get("/api/auth/invites/{code}", ({ response }) => response(200).json({ valid: true })),
    http.post("/api/auth/register", ({ response }) => response(201).json(ME)),
  );
  const { router } = renderApp("/register?invite=good-code");
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText("Username"), "alice");
  await user.type(screen.getByLabelText("Password"), "long enough");
  await user.click(screen.getByRole("button", { name: "Create account" }));
  await waitFor(() => expect(router.state.location.pathname).toBe("/settings"));
  expect(router.state.location.hash).toBe("#api-key");
});

test("a 401 during use sends the learner to the login page (frontend.md §10)", async () => {
  const { router, queryClient } = renderApp("/settings");
  expect(await screen.findByRole("heading", { name: "Settings" })).toBeInTheDocument();
  server.use(
    http.get("/api/me/settings", () =>
      HttpResponse.json(errorBody("unauthorized", "Log in."), { status: 401 }),
    ),
  );
  // The session expired: the next call answers 401 → the cache is dropped, nobody is logged
  // in → RequireAuth redirects, keeping the page as next.
  await queryClient.invalidateQueries({ queryKey: qk.settings });
  await waitFor(() => expect(router.state.location.pathname).toBe("/login"));
  expect(router.state.location.search).toBe("?next=%2Fsettings");
  expect(queryClient.getQueryData(qk.settings)).toBeUndefined();
});

test("next never leaves the app (no open redirect)", () => {
  expect(safeNext("/topics/3")).toBe("/topics/3");
  expect(safeNext("https://evil.example")).toBe("/");
  expect(safeNext("//evil.example")).toBe("/");
  expect(safeNext("/\\evil.example")).toBe("/");
  expect(safeNext(null)).toBe("/");
});
