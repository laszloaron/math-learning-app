import { render, screen } from "@testing-library/react";

import { Placeholder } from "./Placeholder";

test("renders the placeholder", () => {
  render(<Placeholder />);
  expect(screen.getByText(/frontend chassis/i)).toBeInTheDocument();
});
