# ClaimPilot AI: frontend

Next.js 16 (App Router, TypeScript, Tailwind) dashboard for adjusters and supervisors.
The AI drafts; a person reviews, corrects and approves.

## How it fits together

- **Login:** Supabase Auth (email + password) in the browser. The session lives in
  `localStorage`, and `src/lib/supabase.ts` is used for nothing else.
- **Data:** everything comes from the FastAPI backend (`src/lib/api.ts`). Each request
  sends the Supabase access token, and the backend verifies it and loads the role. The
  browser never decides permissions: hiding a button is only a convenience.
- **Types:** `src/lib/api-schema.ts` is generated from the backend's OpenAPI schema, so a
  Python model change shows up as a TypeScript error.
- **Rendering:** pages are client components wrapped in `<Suspense>` (Cache Components is
  on). Data loads in the browser after login.

| Page           | What it does                                                                   |
| -------------- | ------------------------------------------------------------------------------ |
| `/login`       | Staff sign-in                                                                  |
| `/claims`      | Queue: claim #, channel, status, flags, created; filter by status (`?status=`) |
| `/claims/new`  | Paste a claim → create + analyze (10-20 s) → review screen                     |
| `/claims/[id]` | Review screen (see below)                                                      |
| `/metrics`     | Supervisors only: latency, cost per claim, manual-review rate, per-step table  |

On the review screen:

- **Left:** the original text, with the evidence quotes highlighted. You can switch to the
  masked text the AI saw.
- **Right:**
  - the fields, each with a confidence badge (amber below 70%)
  - correct-fields form
  - rule flags
  - cited policy wording
- **Bottom:** the approve step (with a confirmation checkbox) and the audit history.

## Run locally

```bash
cp .env.example .env.local     # then fill in the publishable key
npm install
npm run dev                    # http://localhost:3000 (backend on :8000); fails if 3000 is taken
```

Restart `npm run dev` after editing `.env.local` (`NEXT_PUBLIC_*` values are baked in at start).
Use `http://localhost:3000`, not `127.0.0.1:3000`. The backend's CORS allows only
`FRONTEND_ORIGIN`, which is `http://localhost:3000` by default.

## Checks

```bash
npm run lint          # ESLint
npm run typecheck     # TypeScript, strict
npm test              # Vitest unit tests (src/lib/*.test.ts)
npm run format        # Prettier
npm run build         # production build
```

## Regenerate API types after a backend change

```bash
cd ../backend && python -m scripts.export_openapi   # writes frontend/openapi.json
cd ../frontend && npm run gen:api                   # writes src/lib/api-schema.ts
```
