// The one error type of the API client (frontend.md §4, §10). The backend answers every error
// with `{ error: { kind, message, question?, suggestions? } }` (architecture.md §6); the
// client turns it into an ApiError, so every caller gets the same shape.
import type { components } from "@/api/schema";

type ErrorDetail = components["schemas"]["ErrorDetail"];

export class ApiError extends Error {
  readonly status: number;
  readonly kind: string;
  /** Only for `needs_clarification` (US-09). */
  readonly question: string | null;
  readonly suggestions: string[];

  constructor(status: number, detail: ErrorDetail) {
    super(detail.message);
    this.name = "ApiError";
    this.status = status;
    this.kind = detail.kind;
    this.question = detail.question ?? null;
    this.suggestions = detail.suggestions ?? [];
  }
}

/** Status 0: the request never got an answer (server down, network lost). */
export const NETWORK_ERROR = { kind: "network", message: "The server is not reachable." };

export function isApiError(error: unknown, kind?: string): error is ApiError {
  return error instanceof ApiError && (kind === undefined || error.kind === kind);
}

/** The text to show for any error a query or mutation throws. */
export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  return "Something went wrong. Try again.";
}

export async function toApiError(response: Response): Promise<ApiError> {
  try {
    const body = (await response.clone().json()) as { error?: ErrorDetail };
    if (body.error?.kind && body.error.message) return new ApiError(response.status, body.error);
  } catch {
    // not JSON: a proxy error page or an empty body
  }
  const message =
    response.status >= 500 ? "The server had a problem. Try again." : "The request failed.";
  return new ApiError(response.status, { kind: `http_${response.status}`, message });
}
