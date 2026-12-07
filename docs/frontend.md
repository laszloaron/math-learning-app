# Frontend design (DRAFT)

> **Status: DRAFT** (2026-12-05). Builds on [architecture.md](architecture.md) §6 (public API) and §7 (stack and rules), on [user_stories.md](user_stories.md) for behaviour, and on [backend.md](backend.md) §3–§4 for the resource states the UI shows. §12 lists what this doc changed in the other docs.

## 1. Decisions

| # | Decision | Reason |
|---|---|---|
| F1 | **The URL holds what should survive a reload and be linkable: the open page in the middle** (new topic, a topic, a test result, the exam, settings). **The right panel (Q&A, practice test) is not in the URL.** | A reload during a practice test counts as *Exit test* (US-28), so the test must not reopen by itself. The Q&A panel's visibility comes from the server (F4), so it needs no URL either. |
| F2 | **The exam is its own route outside the app shell** (`/exam/:testId`), not a modal over the shell. | US-29: "nothing else in the app can be used". If the route doesn't render the sidebar, the Q&A panel and the top bar, nothing in them can be clicked. A Zustand "exam lock" that every panel has to check is easy to get wrong. |
| F3 | **The breadcrumb trail lives in the router's `location.state`**, not in Zustand. Fallback: the `lineage` from the backend. | The browser stores history state per history entry: *Back*, *Forward* and reload give the right trail with no code. A Zustand copy would have to be kept in sync with the history by hand. |
| F4 | **The Q&A panel is shown for the open topic when the learner clicked *Ask* or the topic's chat has messages.** Closing it deletes the session (US-34), and then it has no messages. | US-34 has no "hide without deleting" action, so "the chat exists" and "the panel is visible" are the same fact. Deriving it from the server means switching topics and reloading need no extra state. |
| F5 | **Route modules (`pages/`) are thin and mirror the URL tree. The logic lives in feature folders (`features/`).** | Pages map one-to-one to URLs, so you can find the file from the address bar. Most feature components appear on several pages (the video config form appears on the new-topic page and the topic page, `ModelSelect` everywhere), so organizing everything by route would duplicate them. |
| F6 | **`components/` holds presentational components only: props in, no data fetching, no feature imports.** Components that fetch data (`ModelSelect`, `LlmGatedButton`) live in `features/llm/`. | Presentational components can be tested and reused without a QueryClient or mocked API. architecture.md §7 puts `ModelSelect` in `components/`; it needs the models query, so it moves (§12). |
| F7 | **Manual route table in `app/router.tsx`** with `createBrowserRouter` and lazy pages. No file-based routing plugin. | About 8 routes. A data router is needed anyway for `useBlocker` (exam). A codegen plugin is not worth it at this size. |
| F8 | **Forms use plain controlled state.** No form library or client schema library. | The largest form has 6 fields. The backend validates (422 with a message) and owns the rules (architecture.md §7). A client schema would duplicate them. |
| F9 | **Desktop-first.** At widths ≥ 1024 px all three panels are visible. Below that, the sidebar and the right panel open as sheets over the content. | No user story needs mobile. The three-panel layout needs ~1200 px to be comfortable. Sheets keep it usable on a tablet at little cost. |
| F10 | **Tailwind with semantic design tokens (CSS variables), component variants with `cva`.** No CSS modules, no CSS-in-JS. | One styling system. Tokens make a later dark theme a matter of changing variables (§9). |

## 2. Routes

| URL | Layout | Page (`src/pages/…`) | Middle panel shows | Auth |
|---|---|---|---|---|
| `/login?next=` | `PublicLayout` | `LoginPage` | login form (US-01) | public only¹ |
| `/register?invite=` | `PublicLayout` | `RegisterPage` | invite check → form or "invalid invite" (US-40) | public only¹ |
| `/` | `AppShell` | — | redirects to `/topics/new` | required |
| `/topics/new?title=&from_prerequisite=&from_concept=` | `AppShell` | `topics/NewTopicPage` | "What math concept would you like to learn today?" + config (US-07–US-11) | required |
| `/topics/:topicId` | `AppShell` | `topics/TopicPage` | title, breadcrumb, prerequisites, explanation, actions (US-12–US-24) | required |
| `/topics/:topicId/tests/:testId/result` | `AppShell` | `topics/TestResultPage` | score, per-question answers, *Explain* (US-30, US-31) | required |
| `/exam/:testId` | `ExamLayout` (no shell) | `exam/ExamPage` | the exam, centred (US-29) | required |
| `/settings` | `AppShell` (no Q&A panel; a pinned practice test stays, §3) | `SettingsPage` | API key, helper models, delete account (US-43–46) | required |
| `*` | `PublicLayout` | `NotFoundPage` | | — |

¹ A logged-in learner who opens `/login` is sent to `?next=` (only a path inside the app) or `/`; on `/register` to `/settings#api-key`. `PublicOnly` makes this redirect, also right after a successful login or registration: one place decides, so the form and the guard can't race. (A logged-in learner who opens an invite link therefore also lands on the settings.)

- **Prefill through query parameters** (`/topics/new?title=Eigenvectors&from_prerequisite=42`): a prerequisite click (US-14) or a Q&A concept click (US-36) can be reloaded and still links back when generation starts. The page passes `from_prerequisite` / `from_concept` to `POST /api/topics`.
- **After registration** the learner is sent to `/settings#api-key` (US-40 → US-43).
- **Result in the middle, not on the right**: *Explain* opens the Q&A panel on the right (US-31), so the result and the chat must be visible together. Both modes therefore show results in the middle; the practice panel offers *View result* after *Evaluate*.
- **`app/paths.ts`** builds every URL (`paths.topic(id)`, `paths.newTopic({title, fromPrerequisite})`, `paths.testResult(topicId, testId)`, `paths.exam(id)`). No hand-built URL strings in components.

### Route tree

```tsx
createBrowserRouter([
  { element: <PublicLayout />, children: [
      { element: <PublicOnly />, children: [
          { path: "/login", lazy: () => import("@/pages/LoginPage") },
          { path: "/register", lazy: () => import("@/pages/RegisterPage") },
      ]},
  ]},
  { element: <RequireAuth />, errorElement: <RouteError />, children: [
      { element: <AppShell />, children: [
          { index: true, element: <Navigate to="/topics/new" replace /> },
          { path: "/topics/new", lazy: () => import("@/pages/topics/NewTopicPage") },
          { path: "/topics/:topicId", lazy: () => import("@/pages/topics/TopicPage") },
          { path: "/topics/:topicId/tests/:testId/result", lazy: () => import("@/pages/topics/TestResultPage") },
          { path: "/settings", lazy: () => import("@/pages/SettingsPage") },
      ]},
      { path: "/exam/:testId", lazy: () => import("@/pages/exam/ExamPage") },
  ]},
  { path: "*", lazy: () => import("@/pages/NotFoundPage") },
]);
```

## 3. Layout

```
┌──────────────────────────────────────────────────────────────────────────┐
│ TopBar: app name · [LlmStatusIndicator] · Settings · Log out             │
├────────────┬─────────────────────────────────────────┬───────────────────┤
│ Sidebar    │ Middle (<Outlet/>)                      │ RightPanel        │
│ [New topic]│ Breadcrumb: SVD › Eigenvectors          │ ┌───────────────┐ │
│ [Search…]  │ Title            [Video][Test][Ask][⋯]  │ │ PracticeTest  │ │
│ • SVD  ◌   │ Prerequisites: [chip][link][label]      │ │ (if open)     │ │
│ • PCA      │ ─────────────────────────────────────── │ ├───────────────┤ │
│ • …        │ Explanation (MathMarkdown, ~70ch wide)  │ │ Q&A panel     │ │
│            │                                         │ │ (if shown,F4) │ │
└────────────┴─────────────────────────────────────────┴───────────────────┘
  16rem              minmax(0, 1fr)                       26rem, only if non-empty
```

- CSS grid `grid-cols-[16rem_minmax(0,1fr)_26rem]` (the last column only while the right panel has content); each column scrolls on its own (`overflow-y-auto`, the page itself doesn't scroll).
- **Each panel is mounted once**: as a column at ≥ 1024 px, as a sheet below (`useMediaQuery`), not both hidden by CSS. Two copies would hold two drafts and model choices. The right panel lives in `app/layouts/RightPanel.tsx`; its topic is the `topicId` of the URL.
- **Right panel:** when both are open (assumption 5), the practice test is on top and the chat below, split 50/50. Each has a header that can collapse it to a title bar. The column disappears when both are closed.
- **The practice test is pinned:** it stays open while the learner navigates to other topics (US-28: "the rest of the app stays usable"). Its header names its topic. **The Q&A panel follows the topic in the URL** (F4).
- On `/topics/new`, `/settings` and the result page of another topic, the chat panel is not shown; a pinned practice test still is.

## 4. Folder structure

```
frontend/
├── Dockerfile  Caddyfile  index.html  vite.config.ts  tsconfig.json
├── package.json                  # scripts: dev, build, test, lint, gen:api
└── src/
    ├── main.tsx
    ├── api/
    │   ├── schema.d.ts           # GENERATED by openapi-typescript (npm run gen:api), never edited
    │   ├── client.ts             # openapi-fetch client + middleware (error mapping, 401)
    │   └── errors.ts             # ApiError {status, kind, message}
    ├── app/
    │   ├── router.tsx            # route table (§2)
    │   ├── paths.ts              # URL builders
    │   ├── providers.tsx         # QueryClient, Tooltip/Toast providers, EventStream
    │   ├── uiStore.ts            # Zustand: right panel (§7)
    │   ├── guards/               # RequireAuth, PublicOnly
    │   ├── layouts/              # AppShell, TopBar, RightPanel, PublicLayout, ExamLayout
    │   └── RouteError.tsx
    ├── pages/                    # one file per route; mirrors the URL tree (F5)
    │   ├── LoginPage.tsx  RegisterPage.tsx  SettingsPage.tsx  NotFoundPage.tsx
    │   ├── topics/  NewTopicPage.tsx  TopicPage.tsx  TestResultPage.tsx
    │   └── exam/    ExamPage.tsx
    ├── features/                 # the epics; each has api.ts (hooks) + components
    │   ├── auth/  account/  llm/  topics/  prerequisites/  video/  tests/  chat/
    ├── components/               # presentational only (F6)
    │   ├── ui/                   # Button, Dialog, Popover, … (§6.1)
    │   └── …                     # MathMarkdown, PromptField, AsyncState, … (§6.2)
    ├── lib/
    │   ├── events.ts             # the one SSE connection + event → cache mapping
    │   ├── queryKeys.ts          # query key factory
    │   ├── cn.ts                 # clsx + tailwind-merge
    │   ├── session.ts            # switchSession (§5.1 auth)
    │   ├── trail.ts              # breadcrumb trail in location.state (F3, §5.2)
    │   └── hooks/                # useDebouncedCallback, useInterval, usePageHide, useMediaQuery, useDocumentTitle
    ├── styles/index.css          # Tailwind, @theme tokens, KaTeX CSS, prose tweaks
    └── test/                     # setup, MSW handlers, render helpers
```

**Import rules** (enforced with `eslint-plugin-import` `no-restricted-paths`):
- `pages → features → components / lib / api`. Never upwards.
- `components/` imports only `components/` and `lib/cn`.
- A feature may use another feature's components or hooks through that feature's `index.ts` (e.g. `topics` uses `video/VideoConfigForm` for US-11). No cycles.
- Only `features/*/api.ts` and `lib/events.ts` call the API client.

## 5. Hooks

All server data goes through TanStack Query hooks in `features/*/api.ts` (architecture.md §7). Every key comes from `lib/queryKeys.ts`, so the SSE mapping (§8) and the hooks can't disagree:

```ts
export const qk = {
  me: ["me"] as const,
  llmStatus: ["llm", "status"] as const,
  models: ["models"] as const,
  settings: ["settings"] as const,
  topics: { all: ["topics"] as const,
            list: () => ["topics", "list"] as const,
            detail: (id: number) => ["topics", id] as const,
            suggestions: ["topics", "suggestions"] as const,
            deleteImpact: (id: number) => ["topics", id, "delete-impact"] as const },
  videos: (topicId: number) => ["topics", topicId, "videos"] as const,
  tests:  (topicId: number) => ["topics", topicId, "tests"] as const,
  test:   (id: number) => ["tests", id] as const,
  result: (id: number) => ["tests", id, "result"] as const,
  chat:   (topicId: number) => ["topics", topicId, "chat"] as const,
  invite: (code: string) => ["invite", code] as const,
};
```

Keys under a topic start with `["topics", id]`, so deleting a topic removes all its cached data with one `removeQueries`.

### 5.1 Data hooks per feature

| Feature | Queries | Mutations | Notes |
|---|---|---|---|
| `auth` | `useMe()` | `useLogin`, `useLogout`, `useRegister`; `useInvite(code)` (query) | Login, register, logout, account deletion and a 401 drop every cached answer (`lib/session.ts` `switchSession`): one learner's cache must never show for the next on the same browser (US-01). `me` is overwritten, not removed: the guards observe it, and an observer of a removed query would not see the change. `useMe` answers `null` on 401. |
| `account` | `useSettings()` | `useSaveApiKey`, `useDeleteApiKey`, `useUpdateSettings`, `useDeleteAccount` | Saving or removing a key refetches the settings, the models and `llmStatus` (the answer is only the key info; the status also arrives as an `llm.status` event). |
| `llm` | `useLlmStatus()`, `useModels()` | `useCheckLlmStatus` (*Check again*) | `useLlmStatus` loads `GET /api/llm/status` once; then SSE writes it with `setQueryData` (`staleTime: Infinity`). |
| `topics` | `useTopics()`, `useTopic(id)`, `useSuggestions()`, `useDeleteImpact(id, {enabled})` | `useCreateTopic`, `useRenameTopic`, `useDeleteTopic`, `useRetryTopic` | `useSuggestions`: `staleTime: Infinity`, enabled only when the status is `connected`. It is an LLM call on the learner's key, so it must not run on every visit to `/topics/new`. |
| `prerequisites` | — | `useOpenPrerequisite` (`POST …/open`, run on click), `useMarkKnown`, `useUnlockTopic` | `useUnlockTopic` lives here, not in `topics`: unlocking is Epic 3, and `topics` renders this feature, so the other way round would be an import cycle. |
| `video` | `useVideos(topicId)` | `useRequestVideo`, `useCancelVideo`, `useRetryVideo` | |
| `tests` | `useTests(topicId)`, `useTestResult(id)` | `useOpenTest`, `useCreateTest`, `useEvaluateTest`, `useRetryTest`, `useExplainQuestion`; plain functions `saveAnswers`, `sendHeartbeat`, `sendLeaveBeacon` | `useOpenTest` (`POST /api/tests/{id}/open`) runs once when the test page or panel mounts; it starts the test (`in_progress`, backend.md §6.6) and returns the questions, which `useAnswerDraft` keeps. It is a mutation, not a query, so nothing refetches it: a refetch would reopen the test and must not reset the answers being typed. Saving answers is a plain function, not a mutation: `useAnswerDraft` calls it on its debounce and shows "Saving… / Saved / Not saved" itself, so a failed save doesn't toast on every keystroke. `useEvaluateTest` sends the latest answers in the evaluate call (the backend accepts them there), so no pending save can race it. *Explain* has no dropdown; it uses the model the chat panel would preselect (`useDefaultModel("chat")` in `llm`). |
| `chat` | `useChat(topicId)` | `useAsk`, `useContinue`, `useRetryQuestion`, `useCloseChat` | Each answers the whole chat, written with `setQueryData`; the answer arrives through `chat.updated`. `useContinue` and `useRetryQuestion` take the learner's question id. |

**A generation that takes a model** (create topic, ask; later video and test) **also invalidates `settings`**: the backend stores the model as the learner's `last_models` choice, and the next `ModelSelect` preselects from it.

**Mutations don't update the cache by hand.** They return the resource, and the hook either writes it with `setQueryData` (same shape) or invalidates the key. SSE invalidates again when the background job changes it. One rule, no optimistic copies of server state. The one exception is answers (§5.2).

### 5.2 Behaviour hooks (no fetching of their own)

| Hook | Where | Does |
|---|---|---|
| `useLlmGate()` | `features/llm` | `{ enabled, hint }` from `useLlmStatus` + the SSE connection state. Every button that starts an LLM call uses it through `LlmGatedButton` (US-39). |
| `useTrail(lineage)`, `useNavigateWithTrail()`, `useCarryTrail()` | `lib/trail.ts` | Reads the breadcrumb from `location.state.trail` (`{id, title}[]`, without the current topic). Falls back to `topic.lineage`. `navigateWithTrail(to, current, targetId?)` appends the current topic and cuts the trail where the target already is (no loops); `useCarryTrail` keeps the trail from `/topics/new` to the created topic. A click in the sidebar starts a new trail (F3). In `lib/`, not `features/topics`, because `topics` (breadcrumb) and `prerequisites` (opening one) both use it, and `topics` renders `prerequisites`. |
| `useOpenPrerequisite()` | `features/prerequisites` | Calls `…/open`: existing topic → `navigateWithTrail(paths.topic(id))`; otherwise → `navigateWithTrail(paths.newTopic({title, fromPrerequisite}))` (US-14). |
| `useAnswerDraft(test)` | `features/tests` | Local answer state for the open test, initialised from the server once. Each change triggers a debounced `PUT /answers` (800 ms) with the full answer set (a cleared answer is sent as `null`). It is the single source while the test is open, so a refetch can't overwrite typing. |
| `useTestPresence(testId, getAnswers)` | `features/tests` | While a test is open: `POST /heartbeat` every 15 s, and on `pagehide` `navigator.sendBeacon('/api/tests/{id}/leave', blob(answers))` (backend.md §6.6). Same-origin, so the session cookie goes with the beacon. |
| `useExamBlocker(onConfirm)` | `features/tests` | `useBlocker` from React Router for in-app navigation (e.g. *Back*), shown as the US-29 confirmation dialog. Also registers `beforeunload` while the exam is open, so the browser asks before a reload or tab close (US-29, decided 2026-12-05). |
| `useChatVisible(topicId)` | `features/chat` | F4: `askClicked.has(topicId) \|\| chat.messages.length > 0`. |
| "video ready" toast (the `onVideoReady` effect of `app/EventStream.tsx`, not a separate hook) | `app/` | Fed by the SSE mapping: when a video of any topic goes from `generating` to `ready`, shows a toast with a link to the topic (US-20). Needs `topic_id` on the event (§12). |
| `useDebouncedCallback`, `useInterval`, `usePageHide` | `lib/hooks` | Generic helpers. |

## 6. Components

### 6.1 UI primitives (`components/ui/`)

Thin wrappers that set the styling once. Radix supplies behaviour and accessibility; we supply the look.

| Component | Built on | Variants / props | Used by |
|---|---|---|---|
| `Button` | `<button>` + `cva` | `variant: primary \| secondary \| ghost \| danger`, `size: sm \| md`, `loading` (spinner, keeps width) | everywhere |
| `IconButton` | `Button` | required `label` (aria-label + tooltip) | sidebar, panel headers |
| `Input`, `Textarea` | native | `invalid`; `Textarea` auto-grows | forms, answers, chat |
| `Field` | — | `label`, `hint`, `error`, `counter` (`n / max`) | every form field |
| `Select` | Radix Select | grouped options, item badge slot | `ModelSelect`, settings |
| `SegmentedControl` | Radix ToggleGroup (single) | `options`, `value` | detail level, mode, difficulty |
| `CheckboxGroup` | Radix Checkbox | `options`, `value[]` | question types (US-26) |
| `Dialog` | Radix Dialog | `title`, `description`, `footer`, `size` | configs, player, rename |
| `ConfirmDialog` | `Dialog` | `tone: default \| danger`, `confirmLabel`, `onConfirm` (async, shows loading) | delete topic, close chat, exam exit, delete account. Never `window.confirm` (architecture.md §7). |
| `Popover` | Radix Popover | | Video/Test menus, LLM hint |
| `DropdownMenu` | Radix DropdownMenu | | topic `⋯` menu (rename, delete) |
| `Tooltip` | Radix Tooltip | a span around the child, the same tree with and without a hint (otherwise a button that gets or loses its hint is replaced and loses focus); while there is a hint the span is focusable, so it works on disabled buttons; `focusable={false}` for an enabled child (`IconButton`), so it is one tab stop, not two. Needs `TooltipProvider` (in `app/providers.tsx`) | disabled-button hints (US-39), icon labels |
| `Toaster` + `toast()` (`toastStore.ts`) | Radix Toast | `tone`, action link | "video ready", errors from mutations |
| `Sheet` | Radix Dialog | `side: left \| right` | sidebar / right panel below 1024 px (F9) |
| `Spinner` | SVG | `size`; `role="status"` + hidden label | loading signs (US-03, US-20) |
| `StatusDot` | — | `tone: ok \| warn \| error \| muted` + text label | LLM status |
| `Badge` | — | `tone` | test state, "recommended" model |
| `Skeleton` | — | | first loads |
| `Panel` | — | `title`, `actions`, `collapsible`, body scrolls | right-panel sections, settings cards |
| `EmptyState` | — | `title`, `text`, `action` | empty sidebar, no tests |

### 6.2 Shared domain components (`components/`, still presentational)

| Component | Does | Why shared |
|---|---|---|
| `MathMarkdown` | All LLM text: `react-markdown` + `remark-gfm` + `remark-math` + `rehype-katex`. Raw HTML off (`skipHtml`), **`img` disallowed** (an LLM-written image URL would make the browser contact an outside server), links get `target=_blank rel="noopener noreferrer"`, KaTeX `throwOnError: false`, `trust: false`; **KaTeX pinned to 0.19.1**, the version the backend checks every formula with (`backend/src/app/pipelines/explanation/katex/VERSION`), so a formula that passed the check renders the same here. Memoised on the text. `variant: article \| chat \| compact` picks the `prose` size. | architecture.md §7: one renderer, so the XSS rules are in one place. Used by explanation, questions, results, chat. |
| `PromptField` | The optional free-text prompt with max length and counter (4 000, backend.md §6.7). | Same field in topic, video and test configs. |
| `AsyncState` | Renders by status: `generating` → spinner + text; `failed` → error message + *Retry* (gated); `ready` → children. | The same generate/fail/retry pattern for topic (US-38), video (US-24), test generation and evaluation. |
| `GenerationsMenu` | Popover with a list of rows (label, state badge, action) and a *Generate new* footer; shows the busy state on its trigger. | The Video menu (US-22) and Test menu (US-25) have the same shape. |
| `ConfigForm` | Layout of a config panel: fields, then a footer with the model select slot and the submit button. | New topic, video, test configs look and behave the same. |
| `ChipButton` | Pill button, `state: action \| link \| label \| disabled`, optional note. | Prerequisites (4 states), suggestions, clarification suggestions, Q&A concepts. |

### 6.3 Feature components

**`llm/`**: `LlmStatusIndicator` (dot + label in the top bar; a click opens a popover with the hint and a *Check again* button, architecture.md §5; "Server not reachable" while SSE is down), `ModelSelect` (`panel: "explanation" | "video" | "test" | "chat"`, the `last_models` keys of backend.md §3.0; options from `useModels`, grouped by tier, `recommended_for` shown as a badge; preselects `settings.last_models[panel]`), `LlmGatedButton` (`Button` + `useLlmGate`; disabled with the hint as its tooltip).

**`auth/`**: `LoginForm` (one general error, US-01), `RegisterForm`, `InvalidInviteNotice`.

**`account/`**: `ApiKeyCard` (provider select from `settings.providers`, password input, *Save* verifies; shows provider + `…last4` + *Remove*; spending-limit advice, US-43/44), `DeleteAccountCard` (password + `ConfirmDialog`, US-45). `HelperModelsCard` (two `ModelSelect`s with no `panel`, US-46) lives in `llm/`: `ModelSelect` reads `account`'s settings, so `account` using `llm` would be a cycle.

**`topics/`**:
- `TopicSidebar` (with the search field inline: a client-side filter on the loaded titles, case- and accent-insensitive; the list is small, so no request per keystroke) → `TopicList`, `TopicListItem` (title, `Spinner` when any `*_busy` is true (US-03), `TopicActionsMenu`).
- `NewTopicForm`: topic field, `SuggestionChips` (US-08), `SegmentedControl` detail level, `PromptField`, `ModelSelect panel="explanation"`, *Add video* toggle that reveals `VideoConfigForm` (US-11), *Generate* (`LlmGatedButton`, loading during stage 0). On a clarification answer it shows `ClarificationBox` (question + suggestion chips that fill the field, US-09) and keeps the input (US-38).
- `TopicHeader`: `Breadcrumb`, title, `VideoMenu`, `TestMenu`, *Ask*, `TopicActionsMenu`. Video, Test and Ask are enabled only when `explanation_unlocked` is true (the backend's flag; it also refuses these calls with 409 before that). Disabled, their tooltip says "Read the explanation first."
- `ExplanationSection`: locked → a short note + `PrerequisiteList` + `UnlockButton`; unlocked → `PrerequisiteList` (read-only) + `MathMarkdown variant="article"`.
- `TopicActionsMenu` → `RenameTopicDialog` (US-05), `DeleteTopicDialog` (loads `useDeleteImpact` when it opens and names the linking topics, US-06).

**`prerequisites/`**: `PrerequisiteList`, `PrerequisiteItem` (maps `state` → `ChipButton`: `open` → action + "I know this" (US-15); `linked` → link; `known` → label; `link_deleted` → label + "The linked topic was deleted." (US-42)). `UnlockButton` ("I have learnt everything…", US-16). "No prerequisites found" when the list is empty (US-13). The client only reads `state` (backend.md §4).

**`video/`**: `VideoMenu` (`GenerationsMenu`: each video with state; a `queued` video shows "Starts when the explanation is shown" while the explanation is ready but locked, with no spinner (backend.md §4, `video_busy`); the running or queued one has *Cancel generation*; *Generate new* is disabled on **every** topic while any topic in `useTopics()` has `video_active`, with a tooltip naming that topic (US-21, one video per learner); the same rule disables the *Add video* toggle of `NewTopicForm`), `VideoConfigForm` (`PromptField` + `ModelSelect panel="video"`, reused by `NewTopicForm`), `VideoConfigDialog`, `VideoPlayerDialog` (`<video controls preload="metadata">` from the video's `url` (`/media/videos/{id}/video.mp4`, given by the backend, not built by the client); subtitles are burned in (video-pipeline.md step 5), so no `<track>`; *Download* link for the video and the `.srt`, US-23).

- `VideoMenu` gets the blocking topic (`blockedBy`, from `activeVideoTopic(useTopics())`) from the page as a prop: `topics` uses `video` (the *Add video* form), so `video` reading the topic list would be an import cycle. *Cancel generation* deletes the video (backend `VideoService.cancel`); a ready video has *Watch*, which opens the player. *Retry* of a failed video is also blocked while another video is active (US-21).

**`tests/`**:
- `TestMenu` (`GenerationsMenu`: state → *Start* / *Continue* / *In progress* (exam, no action) / *View result* / error + *Retry*, US-25), `TestConfigDialog` (`CheckboxGroup` types (≥ 1), `SegmentedControl` mode and difficulty (default *Medium*), `PromptField`, `ModelSelect panel="test"`, US-26).
- `runner/`: `TestRunner` (shared by both modes: `QuestionView` + `QuestionNav` (*Previous* / *Next*, dots showing answered questions) + *Evaluate* / *Exit test*; behaviour comes in through props, so the two modes only differ in their container), `QuestionView` (stem through `MathMarkdown`, then the input by type), `McAnswer` (Radix RadioGroup), `NumericAnswer` (text input, `inputMode="decimal"`; the raw text is sent and the backend parses it (test-pipeline.md §5), so `0,5` and `1/2` are accepted), `TheoryAnswer` (`Textarea`).
- `PracticeTestPanel` (right panel: `TestRunner`; *Exit* saves and closes; *Evaluate* → evaluating → *View result* link), `ExamView` (used by `ExamPage`).
- *Evaluate* and *Exit test* are **not** gated by the LLM status: the learner must always be able to finish (an exam can't be left open); if grading can't run, the test becomes `evaluation_failed` with *Retry*. *Start* on an exam first asks "Start the exam?" (`ConfirmDialog`): opening counts as starting (US-29), so one stray click would otherwise end in an evaluated, empty exam. `useOpenedTest` opens a test once per mount (a ref guard, so StrictMode's second effect run can't reopen an exam, which would count as leaving it).
- `ResultView` → `ResultQuestion` (stem, your answer / "not answered", correct answer, ✓/✗, *Explain* (gated; also disabled while the topic's last chat question is `pending` or `waiting`, tooltip "Finish the open question in the Q&A panel first.") → `useExplainQuestion`, then marks *Ask* clicked for the topic, US-31).

**`chat/`**: `ChatPanel` (`Panel` with `ModelSelect panel="chat"` and a close button → `ConfirmDialog`, US-34), `MessageList` (auto-scroll unless the learner scrolled up), `MessageItem` (by `kind`/`status`: question / `explain_request` (shows `display_text`) / answer via `MathMarkdown variant="chat"` / pending dots / failed + *Retry*), `ConceptCheck` (concept `ChipButton`s → `paths.newTopic({title, fromConcept})`; disabled once `started_topic_id` is set; *Continue*, US-35/36), `ChatComposer` (`Textarea`, Enter sends, Shift+Enter new line; *sending* is disabled while the last question is `pending` or `waiting`, with the reason as tooltip, but typing stays possible; the `ModelSelect` sits in the composer row, not the header, because the 26rem header has no room), `SuggestedPrompts` (when the chat is empty, US-33; a click fills the composer, it doesn't send, so the learner can edit it first). Closing an **empty** chat needs no confirmation (nothing is deleted). Concept chips are also disabled once the question is no longer `waiting` (after *Continue*). `AskButton` (topic header) is gated only by `explanation_unlocked`, not by the LLM status: opening the panel is no LLM call; *Send* is the gated button.

## 7. Client state (Zustand)

Only UI state that several panels share. Server data never goes here (architecture.md §7).

```ts
// app/uiStore.ts — not persisted: a reload resets it, which is what US-28/29 need
interface UiState {
  practiceTest: { testId: number; topicId: number } | null;  // pinned practice test (F1); the
                                         // topic names the panel and closes it on topic.deleted
  askClicked: Set<number>;               // topics where Ask was pressed in this page load (F4)
  collapsed: { test: boolean; chat: boolean };
  sidebarOpen: boolean;                  // sheet states below 1024 px
  rightPanelOpen: boolean;
  openPracticeTest(test: { testId: number; topicId: number }): void;  closePracticeTest(): void;
  markAsk(topicId: number): void;      clearAsk(topicId: number): void;
}
```

Everything else is local component state (form fields) or the URL (§2, F3).

## 8. Live updates (`lib/events.ts`)

One `EventSource('/api/events')`, opened by `<EventStream/>` inside the authenticated tree (architecture.md D11). It turns each event into cache updates with **one pure function**, which is unit-tested:

| Event | Cache action |
|---|---|
| `topic.updated {id}` | invalidate `topics.list`, `topics.detail(id)` |
| `topic.deleted {id}` | `removeQueries(["topics", id])`, invalidate `topics.list`; if the URL shows this topic → `navigate("/topics/new")` + toast; if the pinned practice test belongs to it → close it |
| `video.updated {id, topic_id}` | invalidate `topics.list` (busy sign); fetch `videos(topic_id)` and compare with the cached status → "video ready" toast. Fetched, not only invalidated: the toast must also come when that topic isn't open (US-20), and then the list isn't an active query. |
| `test.updated {id, topic_id}` | invalidate `tests(topic_id)`, `test(id)`, `result(id)`, `topics.list` |
| `chat.updated {topic_id}` | invalidate `chat(topic_id)` |
| `llm.status {status}` | `setQueryData(qk.llmStatus, status)` |

- **Connection state** (`open` / `reconnecting`) is a tiny external store read with `useSyncExternalStore`. The top bar shows "Server not reachable" while it is `reconnecting` (architecture.md §7).
- **On every reconnect, invalidate all active queries.** Events sent while the connection was down are lost, and without the refetch the page would show stale states (e.g. a video that finished during the drop would spin forever).
- The browser reconnects by itself only after a network error. After an HTTP error status (a `502` from the proxy while the backend restarts, a `401` when the session expired) it closes the stream for good, so `lib/events.ts` reopens it with backoff (1, 3, 10, 30 s) and re-checks `me`: a `401` there sends the learner to `/login` through the guard.
- The event types are not in the OpenAPI schema (SSE has none there); `lib/events.ts` types them after `backend/src/app/events/bus.py`.

## 9. Styling

**Stack:** Tailwind CSS v4 (`@theme` in `styles/index.css`), `@tailwindcss/typography` for Markdown, `class-variance-authority` + `clsx` + `tailwind-merge` (`cn()`), `lucide-react` icons, KaTeX CSS imported once.

**Tokens** (CSS variables, used by name; no raw palette colours like `blue-600` in components):

| Group | Tokens | Notes |
|---|---|---|
| Surfaces | `--color-bg`, `--color-surface`, `--color-surface-muted`, `--color-border` | sidebar = surface-muted, middle = bg, panels = surface |
| Text | `--color-text`, `--color-text-muted`, `--color-text-inverted` | |
| Brand | `--color-primary`, `--color-primary-hover`, `--color-on-primary` | one accent colour |
| Status | `--color-success`, `--color-warning`, `--color-danger`, `--color-info` + `*-soft` backgrounds | LLM dot, test result, errors |
| Shape | `--radius-sm/md/lg`, `--shadow-panel`, `--shadow-popover` | |
| Type | `--font-sans` (Inter, self-hosted), `--font-mono`; scale = Tailwind defaults | math keeps KaTeX's fonts |

- **Reading width:** the explanation is limited to ~70 characters (`max-w-prose`) and centred in the middle panel, however wide the screen.
- **Display math** gets `overflow-x: auto`, so a wide formula scrolls instead of widening the panel.
- **Status is never shown by colour alone:** the LLM dot has a text label, ✓/✗ come with "Correct" / "Wrong", and spinners have a hidden label (accessibility).
- **Focus:** one visible focus ring style (`focus-visible:ring-2 ring-primary`) in every primitive.
- **Dark theme:** not in v1 (no user story). Because components use only tokens, it means adding a `[data-theme=dark]` block with other values.
- **Motion:** only the Radix enter/exit transitions and spinners; `prefers-reduced-motion` turns them off.
- **Prose colours:** the typography plugin's `--tw-prose-*` variables are mapped to the tokens on `.math-markdown`, so LLM text follows the theme too.
- **Keyboard and screen readers** (added in implementation-plan 5.8): a *Skip to content* link first in the shell (to `<main id="main">`); every page sets the tab title with `useDocumentTitle` (announced on navigation, tells tabs apart); every interactive element has the one focus ring, also the toast's close button and the chat's suggested prompts; each panel is mounted once (§3), so focus never lands in a hidden copy; sheets are closed when the window gets wide, so they don't pop up again later.

## 10. Errors, loading, auth

- **API client middleware** (`api/client.ts`): turns `{ error: { kind, message } }` into a thrown `ApiError` (also for a non-JSON error page and for no answer at all). On `401` outside `/api/auth/*` it drops the query cache and marks nobody logged in; `RequireAuth` then sends the learner to `/login?next=<current path>`. The auth calls are excluded: a wrong password is a form error, and a 401 on `/api/auth/me` is how the guards learn that nobody is logged in. api/ is the bottom layer, so the app registers this with `onUnauthorized`.
- **Where errors show:** form mutations show the `message` inline in the form (`Field` error or a box above the submit); other mutations show it as a toast; failed jobs show it in `AsyncState`, from the resource's `error` field (§12). One rule in the `QueryClient`'s `MutationCache`: every failed mutation toasts unless it is marked `meta: { inline: true }`. Queries never retry a 4xx.
- **Loading:** first loads show `Skeleton`s; refetches keep the old data on screen (`placeholderData: keepPreviousData` where a key changes).
- **`RouteError`** catches render errors per route, so one broken explanation doesn't blank the whole shell.
- **Exam reopened** (`useOpenTest` → `409`): the backend has started evaluating it (backend.md §6.6). `ExamPage` shows "This exam has ended and is being evaluated" and navigates to the result when the `test.updated` event says `evaluated`.

## 11. Testing and tooling

- **Vitest + Testing Library + MSW.** MSW mocks the API at the network level, so tests use the real generated client and the real query hooks. The handlers are typed from `schema.d.ts`.
- **What to test** (the code that has rules, not every component):
  - `lib/events.ts` mapping: each event → the right invalidations.
  - `PrerequisiteItem`: the four states.
  - `MathMarkdown`: `<script>`, raw HTML, `<img>` and `javascript:` links are not rendered; inline and display math are.
  - `useAnswerDraft` + `useTestPresence`: debounce, beacon payload on `pagehide`, heartbeat interval (fake timers).
  - Exam: *Back* shows the confirmation; confirming evaluates.
  - `LlmGatedButton`: disabled with the hint for each status.
- **Scripts:** `dev` (Vite; proxies `/api` and `/media` to `localhost:8000`; the SSE stream goes through the same proxy), `gen:api` (`openapi-typescript http://localhost:8000/openapi.json -o src/api/schema.d.ts`), `build`, `test`, `lint` (eslint + prettier + `tsc --noEmit`).
- **Path alias** `@/` → `src/`.

**Decided (2026-12-05):** during an exam, `beforeunload` is registered, so the browser asks before a reload or tab close. US-29 makes leaving the page end the exam, and a single accidental `F5` would otherwise grade it at once. The browser shows its own generic text; the exam page already states that leaving ends the exam.

## 12. Changes this doc made in the other docs

All rows were applied on 2026-12-05.

| Doc | Change | Reason |
|---|---|---|
| architecture.md §6 | `video.updated`, `test.updated` events also carry `topic_id`; `chat.updated` carries `topic_id`. | The client must know which topic's queries to invalidate and which topic a "video ready" toast links to (US-20). It is an ID, so the "events carry IDs, not data" rule still holds. |
| architecture.md §6 | `GET /api/topics/{id}` includes `prerequisites` (from `v_prerequisite`), `lineage` (`{id, title}[]`, from `v_topic_lineage`), the `*_busy` flags and `error` (the job's learner message when `failed`). Videos and tests also include `error`. | One request per topic page. The breadcrumb fallback (F3) and the failed states (US-24, US-38) need them, and no endpoint returns them yet. |
| architecture.md §6 | **Merge `POST /api/topics/validate` into `POST /api/topics`:** create runs stage 0 and answers `422 { kind: "needs_clarification", question, suggestions }` instead of creating. | With two calls, the client decides that validation must run before create, which is a business rule in the client (architecture.md §7). A client that skips it creates an unvalidated topic. One call also saves a round trip. |
| architecture.md §6 | A failed chat answer is retried in place: `POST /api/topics/{id}/chat/messages/{mid}/retry`. | A learner message can be `failed` (backend.md §3.5), but no endpoint handled it. Retrying in place keeps the history free of duplicate questions. |
| architecture.md §7 | `ModelSelect` lives in `features/llm/`, not `components/`; the breadcrumb lives in `location.state`, not Zustand; the exam is a route, not a Zustand lock. | F6, F3, F2. |
| backend.md §6.6, §6.7 | `ChatService.retry(message_id)`; stage 0 runs inside `TopicService.create` (`NeedsClarification` → 422); `TopicDetail` schema. | Follows from the API changes above. |
| user_stories.md, backend.md, architecture.md, explanation-pipeline.md | **Decided by the owner (2026-12-05):** Video, Test and Ask work only once the explanation is shown (`explanation_unlocked`), enforced by the services (409). A video requested at setup starts at unlock, through the single `TopicService._unlock`. A queued video counts as busy only while the explanation is generating. | Videos, tests and answers build on the explanation; the learner should read it first. |

## 13. Build order

1. Scaffold: Vite + TS + Tailwind tokens + primitives (`Button`, `Dialog`, `Field`, …), `api/client.ts`, `gen:api`, router with guards, MSW setup.
2. Auth + settings: login, register, API key, `LlmStatusIndicator`, `useLlmGate`, SSE stream.
3. Topics: shell, sidebar (busy signs, search, rename, delete), new-topic page, topic page with `AsyncState`, `MathMarkdown`.
4. Prerequisites + breadcrumb.
5. Q&A panel (concept check, continue, close).
6. Tests: menu, config, `TestRunner`, practice panel, exam route, results, *Explain*.
7. Video: menu, config (also in the new-topic form), player, toast.
8. Responsive sheets, accessibility pass, tests for §11.
