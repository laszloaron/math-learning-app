# frontend

React + TypeScript + Vite single-page app: the three-panel learning UI, the exam route, settings. Built into the `web` image and served by Caddy, which also proxies `/api` and `/media`.

**Detailed plan:** [docs/frontend.md](../docs/frontend.md), build order §13; overall order: [docs/implementation-plan.md](../docs/implementation-plan.md) step 5. Rules: [docs/architecture.md](../docs/architecture.md) §7; API: §6.

## Read before
| Task | Doc sections |
|---|---|
| Routes, layouts | frontend.md §2, §3, F1–F2 |
| Folders, import rules | frontend.md §4 |
| Data and behaviour hooks | frontend.md §5 |
| Components | frontend.md §6 |
| Live updates (SSE) | frontend.md §8; architecture.md §6 |
| Styling | frontend.md §9 |
| Behaviour | user_stories.md (Layout + epics) |

## Commands
- `npm install` · `npm run dev` (proxies to the backend on :8000)
- `npm run lint` (eslint + prettier + tsc) · `npm test`
- `npm run gen:api` (running backend) or `npm run gen:api:file` (from `backend/openapi.json`)

## Hard rules
- Server data only through TanStack Query hooks in `features/*/api.ts`; never copied into Zustand or state (architecture.md §7).
- **Never hand-write API types**: regenerate `src/api/schema.d.ts`.
- Imports: `pages → features → components / lib / api`; `components/` is presentational and imports only `components/` and `lib/cn` (enforced by eslint, frontend.md §4, F6).
- All LLM text through one `MathMarkdown` (raw HTML and `img` off) (frontend.md §6.2).
- No business rules in the client: show what the backend computes (`explanation_unlocked`, prerequisite `state`).
- Tokens only, no raw palette colours; status never by colour alone (frontend.md §9).
- Never `window.confirm`: use `ConfirmDialog`.

## Status
Step 5 in progress (implementation-plan): 5.1–5.9 written and reviewed (API client and types from `backend/openapi.json`, primitives, router and guards, auth, settings, LLM status, SSE, topics, prerequisites, breadcrumb, Q&A panel, tests and exam, video, accessibility polish); test suite run 2026-12-07: 73 passed after 2 code fixes; next: the build and the browser walkthrough (implementation-plan "Step 5 – frontend" items). TypeScript is pinned to 5.9 (openapi-typescript and typescript-eslint don't support 6+ yet), ESLint to 9 (eslint-plugin-import).
