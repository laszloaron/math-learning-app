// The route table (frontend.md §2, F7). Pages are lazy; each page module exports its component
// by name, mapped to the router's `Component` here.
import { createBrowserRouter, Navigate, type RouteObject } from "react-router";

import { PublicOnly } from "@/app/guards/PublicOnly";
import { RequireAuth } from "@/app/guards/RequireAuth";
import { AppShell } from "@/app/layouts/AppShell";
import { ExamLayout } from "@/app/layouts/ExamLayout";
import { PublicLayout } from "@/app/layouts/PublicLayout";
import { RootLayout } from "@/app/layouts/RootLayout";
import { paths } from "@/app/paths";
import { RouteError } from "@/app/RouteError";

export const routes: RouteObject[] = [
  {
    element: <RootLayout />,
    errorElement: <RouteError />,
    children: [
      {
        element: <PublicLayout />,
        children: [
          {
            element: <PublicOnly />,
            children: [
              {
                path: "/login",
                lazy: async () => ({ Component: (await import("@/pages/LoginPage")).LoginPage }),
              },
            ],
          },
          {
            // A new learner adds their API key first (US-40 → US-43).
            element: <PublicOnly redirectTo={paths.settings("api-key")} />,
            children: [
              {
                path: "/register",
                lazy: async () => ({
                  Component: (await import("@/pages/RegisterPage")).RegisterPage,
                }),
              },
            ],
          },
        ],
      },
      {
        element: <RequireAuth />,
        children: [
          {
            element: <AppShell />,
            errorElement: <RouteError />,
            children: [
              { index: true, element: <Navigate to={paths.newTopic()} replace /> },
              {
                path: "/topics/new",
                lazy: async () => ({
                  Component: (await import("@/pages/topics/NewTopicPage")).NewTopicPage,
                }),
              },
              {
                path: "/topics/:topicId",
                lazy: async () => ({
                  Component: (await import("@/pages/topics/TopicPage")).TopicPage,
                }),
              },
              {
                path: "/topics/:topicId/tests/:testId/result",
                lazy: async () => ({
                  Component: (await import("@/pages/topics/TestResultPage")).TestResultPage,
                }),
              },
              {
                path: "/settings",
                lazy: async () => ({
                  Component: (await import("@/pages/SettingsPage")).SettingsPage,
                }),
              },
            ],
          },
          {
            element: <ExamLayout />,
            errorElement: <RouteError />,
            children: [
              {
                path: "/exam/:testId",
                lazy: async () => ({
                  Component: (await import("@/pages/exam/ExamPage")).ExamPage,
                }),
              },
            ],
          },
        ],
      },
      {
        element: <PublicLayout />,
        children: [
          {
            path: "*",
            lazy: async () => ({
              Component: (await import("@/pages/NotFoundPage")).NotFoundPage,
            }),
          },
        ],
      },
    ],
  },
];

export function createAppRouter() {
  return createBrowserRouter(routes);
}
