// Vitest setup (docs/frontend.md §11). MSW handlers are added in implementation-plan 5.1.
import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

afterEach(() => {
  cleanup();
});
