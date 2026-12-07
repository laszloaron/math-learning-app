import "@fontsource-variable/inter";
import "katex/dist/katex.min.css";
import "@/styles/index.css";

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { RouterProvider } from "react-router";

import { Providers } from "@/app/providers";
import { createQueryClient, installSessionHandler } from "@/app/queryClient";
import { createAppRouter } from "@/app/router";

const root = document.getElementById("root");
if (!root) throw new Error("#root is missing in index.html");

const queryClient = createQueryClient();
installSessionHandler(queryClient);
const router = createAppRouter();

createRoot(root).render(
  <StrictMode>
    <Providers queryClient={queryClient}>
      <RouterProvider router={router} />
    </Providers>
  </StrictMode>,
);
