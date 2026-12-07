// US-39, frontend.md §11: an LLM button is disabled with the hint for every status but
// `connected`, and while the server is not reachable.
import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import type { LlmStatus } from "@/api/types";
import { LlmGatedButton } from "@/features/llm/LlmGatedButton";
import { STATUS_VIEW } from "@/features/llm/status";
import { setConnectionState } from "@/lib/events";
import { renderWithProviders } from "@/test/render";
import { http, server } from "@/test/server";

afterEach(() => setConnectionState("connecting"));

function withStatus(status: LlmStatus) {
  server.use(http.get("/api/llm/status", ({ response }) => response(200).json({ status })));
}

test("enabled when connected", async () => {
  const onClick = vi.fn();
  renderWithProviders(<LlmGatedButton onClick={onClick}>Generate</LlmGatedButton>);
  const button = await screen.findByRole("button", { name: "Generate" });
  await waitFor(() => expect(button).toBeEnabled());
  await userEvent.click(button);
  expect(onClick).toHaveBeenCalledOnce();
});

const blocked: LlmStatus[] = [
  "no_key",
  "key_invalid",
  "quota_exceeded",
  "rate_limited",
  "provider_unreachable",
];

test.each(blocked)("disabled with the hint when %s", async (status) => {
  withStatus(status);
  renderWithProviders(<LlmGatedButton>Generate</LlmGatedButton>);
  const button = await screen.findByRole("button", { name: "Generate" });
  await waitFor(() => expect(button).toBeDisabled());
  await userEvent.hover(button.parentElement as HTMLElement);
  expect(await screen.findByRole("tooltip")).toHaveTextContent(STATUS_VIEW[status].hint ?? "");
});

test("disabled while the server is not reachable", async () => {
  renderWithProviders(<LlmGatedButton>Generate</LlmGatedButton>);
  const button = await screen.findByRole("button", { name: "Generate" });
  await waitFor(() => expect(button).toBeEnabled());
  act(() => setConnectionState("reconnecting"));
  expect(button).toBeDisabled();
});

test("the caller's reason wins over the LLM hint", async () => {
  withStatus("no_key");
  renderWithProviders(
    <LlmGatedButton disabledReason="Read the explanation first.">Video</LlmGatedButton>,
  );
  const button = await screen.findByRole("button", { name: "Video" });
  await userEvent.hover(button.parentElement as HTMLElement);
  expect(await screen.findByRole("tooltip")).toHaveTextContent("Read the explanation first.");
});
