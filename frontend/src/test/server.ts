// MSW for the tests (frontend.md §11): the API is mocked at the network level, so tests use the
// real generated client and the real query hooks. Handlers are typed from schema.d.ts through
// openapi-msw: a path, parameter or body the backend doesn't have fails the type check.
import { createOpenApiHttp } from "openapi-msw";
import { setupServer } from "msw/node";

import type { paths } from "@/api/schema";
import type { Me, Settings } from "@/api/types";

export const http = createOpenApiHttp<paths>({ baseUrl: "http://localhost:3000" });

export const ME: Me = { id: 1, username: "alice" };

export const SETTINGS: Settings = {
  small_tasks_model: null,
  checking_model: null,
  small_tasks_default: "gpt-5-nano",
  checking_default: "gpt-5-nano",
  last_models: {},
  key: { provider: "openai", last4: "abcd", verified_at: "2026-12-06T10:00:00Z" },
  providers: [{ id: "openai", label: "OpenAI" }],
};

/** A logged-in learner with a working key; tests override what they need. */
export const defaultHandlers = [
  http.get("/api/auth/me", ({ response }) => response(200).json(ME)),
  http.get("/api/llm/status", ({ response }) => response(200).json({ status: "connected" })),
  http.get("/api/me/settings", ({ response }) => response(200).json(SETTINGS)),
  http.get("/api/models", ({ response }) =>
    response(200).json({
      provider: "openai",
      models: [
        {
          id: "gpt-5",
          label: "GPT-5",
          tier: "strong",
          recommended_for: [],
          input_price: null,
          output_price: null,
        },
        {
          id: "gpt-5-nano",
          label: "GPT-5 nano",
          tier: "small",
          recommended_for: [],
          input_price: null,
          output_price: null,
        },
      ],
      small_default: "gpt-5-nano",
      checking_default: "gpt-5-nano",
    }),
  ),
  http.get("/api/topics", ({ response }) => response(200).json([])),
];

export const server = setupServer(...defaultHandlers);

/** The error body of every backend error (architecture.md §6). */
export function errorBody(kind: string, message: string) {
  return { error: { kind, message, question: null, suggestions: null } };
}
