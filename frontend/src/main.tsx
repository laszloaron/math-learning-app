import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { Placeholder } from "@/pages/Placeholder";
import "@/styles/index.css";

// Chassis only: providers and the router (frontend.md §2) are built in implementation-plan 5.1.
const root = document.getElementById("root");
if (!root) throw new Error("#root is missing in index.html");

createRoot(root).render(
  <StrictMode>
    <Placeholder />
  </StrictMode>,
);
