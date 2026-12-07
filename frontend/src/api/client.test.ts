import { http as rawHttp, HttpResponse } from "msw";

import { api, onUnauthorized } from "@/api/client";
import { ApiError } from "@/api/errors";
import { errorBody, http, server } from "@/test/server";

afterEach(() => onUnauthorized(null));

test("an error answer becomes an ApiError with the backend's kind and message", async () => {
  server.use(
    http.get("/api/topics/{topic_id}", () =>
      HttpResponse.json(errorBody("not_found", "No such topic."), { status: 404 }),
    ),
  );
  const call = api.GET("/api/topics/{topic_id}", { params: { path: { topic_id: 9 } } });
  await expect(call).rejects.toMatchObject({
    status: 404,
    kind: "not_found",
    message: "No such topic.",
  });
  await expect(call).rejects.toBeInstanceOf(ApiError);
});

test("needs_clarification keeps the question and the suggestions (US-09)", async () => {
  server.use(
    http.post("/api/topics", () =>
      HttpResponse.json(
        {
          error: {
            kind: "needs_clarification",
            message: "Which one?",
            question: "Which kind of probability?",
            suggestions: ["Conditional probability", "Bayes' theorem"],
          },
        },
        { status: 422 },
      ),
    ),
  );
  const error = await api
    .POST("/api/topics", {
      body: { topic: "probability", detail_level: "refresh", model: "gpt-5" },
    })
    .catch((e: unknown) => e);
  expect(error).toBeInstanceOf(ApiError);
  expect(error).toMatchObject({
    question: "Which kind of probability?",
    suggestions: ["Conditional probability", "Bayes' theorem"],
  });
});

test("a body that is not the error shape still gives an ApiError", async () => {
  // A proxy error page is not in the schema, so this handler is plain MSW.
  server.use(
    rawHttp.get(
      "http://localhost:3000/api/topics",
      () => new HttpResponse("Bad gateway", { status: 502 }),
    ),
  );
  await expect(api.GET("/api/topics")).rejects.toMatchObject({ status: 502, kind: "http_502" });
});

test("a 401 outside /api/auth/ reports the lost session; on /api/auth/me it doesn't", async () => {
  const lost = vi.fn();
  onUnauthorized(lost);
  server.use(
    http.get("/api/topics", () =>
      HttpResponse.json(errorBody("unauthorized", "Log in."), { status: 401 }),
    ),
    http.get("/api/auth/me", () =>
      HttpResponse.json(errorBody("unauthorized", "Log in."), { status: 401 }),
    ),
  );
  await expect(api.GET("/api/auth/me")).rejects.toMatchObject({ status: 401 });
  expect(lost).not.toHaveBeenCalled();
  await expect(api.GET("/api/topics")).rejects.toMatchObject({ status: 401 });
  expect(lost).toHaveBeenCalledOnce();
});

test("no answer at all is a network ApiError", async () => {
  server.use(http.get("/api/topics", () => HttpResponse.error()));
  await expect(api.GET("/api/topics")).rejects.toMatchObject({ status: 0, kind: "network" });
});
