// frontend.md §11: `PrerequisiteItem`, the four states of `v_prerequisite` (US-13–16, US-42).
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import type { Prerequisite } from "@/api/types";
import { PrerequisiteItem } from "@/features/prerequisites/PrerequisiteList";
import { renderWithProviders } from "@/test/render";

function prerequisite(over: Partial<Prerequisite>): Prerequisite {
  return {
    id: 7,
    position: 0,
    title: "Eigenvectors",
    reason: "SVD is built from them.",
    state: "open",
    linked_topic_id: null,
    linked_topic_title: null,
    ...over,
  };
}

function renderItem(p: Prerequisite, readOnly = false) {
  const handlers = { onOpen: vi.fn(), onKnown: vi.fn(), onFollow: vi.fn() };
  renderWithProviders(<PrerequisiteItem prerequisite={p} readOnly={readOnly} {...handlers} />);
  return handlers;
}

test("open: a button that opens it, and 'I know this'", async () => {
  const h = renderItem(prerequisite({}));
  await userEvent.click(await screen.findByRole("button", { name: "Eigenvectors" }));
  expect(h.onOpen).toHaveBeenCalledWith(7);
  await userEvent.click(screen.getByRole("button", { name: "I know this" }));
  expect(h.onKnown).toHaveBeenCalledWith(7);
});

test("open after unlocking: a plain label, no actions (US-16)", async () => {
  renderItem(prerequisite({}), true);
  expect(await screen.findByText("Eigenvectors")).toBeInTheDocument();
  expect(screen.queryByRole("button")).toBeNull();
});

test("linked: a link to the topic made from it", async () => {
  const h = renderItem(
    prerequisite({ state: "linked", linked_topic_id: 42, linked_topic_title: "Eigenvectors" }),
  );
  const link = await screen.findByRole("link", { name: "Eigenvectors" });
  expect(link).toHaveAttribute("href", "/topics/42");
  await userEvent.click(link);
  expect(h.onFollow).toHaveBeenCalledWith(42);
});

test("linked stays a link after unlocking (US-16)", async () => {
  renderItem(prerequisite({ state: "linked", linked_topic_id: 42 }), true);
  expect(await screen.findByRole("link", { name: "Eigenvectors" })).toBeInTheDocument();
});

test("known: a label, not clickable (US-15)", async () => {
  renderItem(prerequisite({ state: "known" }));
  expect(await screen.findByText("Eigenvectors")).toBeInTheDocument();
  expect(screen.queryByRole("button")).toBeNull();
  expect(screen.queryByRole("link")).toBeNull();
});

test("link_deleted: a label with the note (US-42)", async () => {
  renderItem(prerequisite({ state: "link_deleted" }));
  expect(await screen.findByText("Eigenvectors")).toBeInTheDocument();
  expect(screen.getByText("The linked topic was deleted.")).toBeInTheDocument();
  expect(screen.queryByRole("button")).toBeNull();
  expect(screen.queryByRole("link")).toBeNull();
});
