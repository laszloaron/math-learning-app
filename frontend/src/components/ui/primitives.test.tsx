// The primitives with behaviour (frontend.md §6.1): Button loading, Field wiring, and the
// ConfirmDialog's async confirm; keyboard stops of the tooltip triggers (frontend.md §9).
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { Field } from "@/components/ui/Field";
import { IconButton } from "@/components/ui/IconButton";
import { Input } from "@/components/ui/Input";
import { SegmentedControl } from "@/components/ui/SegmentedControl";
import { TooltipProvider } from "@/components/ui/Tooltip";

test("a loading button is busy and ignores clicks", async () => {
  const onClick = vi.fn();
  render(
    <Button loading onClick={onClick}>
      Save
    </Button>,
  );
  const button = screen.getByRole("button", { name: /Save/ });
  expect(button).toBeDisabled();
  expect(button).toHaveAttribute("aria-busy", "true");
  await userEvent.click(button);
  expect(onClick).not.toHaveBeenCalled();
});

test("Field labels its control and announces the error", () => {
  render(
    <Field label="API key" hint="Starts with sk-" error="The key was rejected.">
      <Input />
    </Field>,
  );
  const input = screen.getByLabelText("API key");
  expect(input).toHaveAttribute("aria-invalid", "true");
  expect(input).toHaveAccessibleDescription("The key was rejected.");
  expect(screen.queryByText("Starts with sk-")).not.toBeInTheDocument(); // the error replaces it
});

test("Field shows the counter, red when over the limit", () => {
  render(
    <Field label="Prompt" counter={{ value: 4001, max: 4000 }}>
      <Input />
    </Field>,
  );
  expect(screen.getByText("4001 / 4000")).toHaveClass("text-danger");
});

function ConfirmHarness({ onConfirm }: { onConfirm: () => Promise<void> }) {
  const [open, setOpen] = useState(true);
  return (
    <>
      <p>{open ? "open" : "closed"}</p>
      <ConfirmDialog
        open={open}
        onOpenChange={setOpen}
        title="Delete this topic?"
        confirmLabel="Delete"
        tone="danger"
        onConfirm={onConfirm}
      />
    </>
  );
}

test("ConfirmDialog closes when the async confirm succeeds", async () => {
  let resolve: () => void = () => {};
  const onConfirm = vi.fn(() => new Promise<void>((r) => (resolve = r)));
  render(<ConfirmHarness onConfirm={onConfirm} />, { wrapper: TooltipProvider });
  await userEvent.click(screen.getByRole("button", { name: "Delete" }));
  expect(screen.getByRole("button", { name: /Delete/ })).toHaveAttribute("aria-busy", "true");
  expect(screen.getByRole("button", { name: "Cancel" })).toBeDisabled();
  resolve();
  await waitFor(() => expect(screen.getByText("closed")).toBeInTheDocument());
});

test("ConfirmDialog stays open and shows the message when the confirm fails", async () => {
  const onConfirm = vi.fn(() => Promise.reject(new Error("The topic is being generated.")));
  render(<ConfirmHarness onConfirm={onConfirm} />, { wrapper: TooltipProvider });
  await userEvent.click(screen.getByRole("button", { name: "Delete" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("The topic is being generated.");
  expect(screen.getByText("open")).toBeInTheDocument();
});

test("SegmentedControl keeps its value when the active item is clicked again", async () => {
  const onChange = vi.fn();
  render(
    <SegmentedControl
      aria-label="Detail level"
      options={[
        { value: "refresh", label: "Refresh" },
        { value: "from_the_beginning", label: "From the beginning" },
      ]}
      value="refresh"
      onValueChange={onChange}
    />,
  );
  await userEvent.click(screen.getByRole("radio", { name: "Refresh" }));
  expect(onChange).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole("radio", { name: "From the beginning" }));
  expect(onChange).toHaveBeenCalledWith("from_the_beginning");
});

test("an enabled IconButton is one tab stop", async () => {
  render(
    <TooltipProvider>
      <IconButton label="Close">x</IconButton>
      <Button>After</Button>
    </TooltipProvider>,
  );
  await userEvent.tab();
  expect(screen.getByRole("button", { name: "Close" })).toHaveFocus();
  await userEvent.tab();
  expect(screen.getByRole("button", { name: "After" })).toHaveFocus();
});

test("a disabled IconButton keeps a focusable wrapper, so its hint is reachable", async () => {
  render(
    <TooltipProvider>
      <IconButton label="Close" disabled>
        x
      </IconButton>
    </TooltipProvider>,
  );
  await userEvent.tab();
  const focused = document.activeElement as HTMLElement;
  expect(focused.tagName).toBe("SPAN");
  expect(focused).toContainElement(screen.getByRole("button", { name: "Close" }));
});
