# CLAUDE.md — React + Vite Frontend

> **⚠️ Deferred / not the deployed UI (Databricks migration).** The shipped UI for the
> Databricks-native stack is the **Streamlit Databricks App** in `app/` (governed, app-SP
> auth, deploys via the bundle, renders charts, closes the feedback loop). This React app
> was never wired to the real API (`handleSendMessage` uses hardcoded templates; `api.ts`
> targets a stale `/api/query/` endpoint; `QueryResponse` ≠ the real `ChatResponse`). It is
> **kept, not deleted**, as a starting point for a future *external* product surface (hosted
> outside Databricks, e.g. Vercel, calling the serving endpoint through a thin backend proxy
> so the token stays server-side). Do not assume it runs.

Guidelines for the frontend project: chatbot UI and visualizations that call the FastAPI backend.

## Stack

- React 18 with TypeScript strict mode.
- Vite for dev server and build. Start locally: `npm run dev`.
- Dev server proxies `/api` to FastAPI (configured in `vite.config.ts`) — no CORS issues during development.

## Project Layout

- `src/pages/` — one file per route/page. Pages compose components and call services.
- `src/components/` — reusable, presentational UI widgets. Components do not call API services directly.
- `src/services/` — all fetch/HTTP logic lives here. Returns typed data. Pages import services; components do not.
- `src/types/` — shared TypeScript interfaces used across components, pages, and services.

## Conventions

- TypeScript strict mode is on. No `any` types. Define explicit interfaces for all API response shapes in `src/types/`.
- Function components only. No class components.
- File naming: PascalCase for components and pages (`ChatMessage.tsx`), camelCase for services and utilities (`api.ts`).
- Do not type props with `React.FC<Props>` — type the function parameter directly: `function ChatMessage({ text }: Props)`.
- CSS: global styles in `index.css`. Component-scoped styles as CSS modules (`Component.module.css`) where isolation is needed. No inline style objects beyond trivial one-liners.
- API base URL comes from `import.meta.env.VITE_API_URL`. Never hardcode `localhost:8000`.
- All fetch calls go through `src/services/api.ts`. Pages and components must not call `fetch` directly.

## Do Not

- Put API call logic inside component or page files — it belongs in `src/services/`.
- Introduce a global state library (Redux, Zustand, etc.) unless local `useState` + Context clearly cannot handle the complexity.
- Bypass the Vite proxy for API calls during development — the proxy avoids CORS issues.
- Commit `.env.local` — only `.env.example` goes to git.
