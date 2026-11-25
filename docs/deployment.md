# Deployment

Three pieces:

```
browser ──► Vercel (Next.js frontend) ──► Render (FastAPI backend) ──► Supabase (Postgres + Auth)
                     │                                     └──────────► OpenAI
                     └── login only ──► Supabase Auth
```

The live app uses the **main Supabase project**, the same one used locally. The test
project is only for `pytest`. Checked against the Render and Vercel docs on 2026-11-25.

## 0. Before you start

- **A separate OpenAI key for production, with a budget.** In platform.openai.com, create
  a key named e.g. `claimpilot-prod` and set a **monthly budget limit** on the project
  ($5 covers about 5,000 claims). A leaked or abused key can then cost at most that.
- In Supabase, **public sign-ups are off** and the **demo password is strong**. Both are
  done (see `docs/progress.md`).

## 1. Backend on Render

1. In [dashboard.render.com](https://dashboard.render.com), go to **New → Blueprint** and
   connect the GitHub repo `claim-pilot`. Render reads [`render.yaml`](../render.yaml).
2. Render asks for each `sync: false` value. Paste them from `backend/.env`, except
   `OPENAI_API_KEY`, which gets the production key from step 0:

   | Key | Value |
   |---|---|
   | `OPENAI_API_KEY` | the production key (`sk-...`) |
   | `DATABASE_URL` | same as `backend/.env` (session pooler URI) |
   | `SUPABASE_URL` | same as `backend/.env` |
   | `SUPABASE_SECRET_KEY` | same as `backend/.env` (`sb_secret_...`) |
   | `OPENAI_MODEL` | `gpt-6-luna` |
   | `OPENAI_EMBEDDING_MODEL` | `text-embedding-3-small` |
   | `FRONTEND_ORIGIN` | `http://localhost:3000` for now; replaced in step 3 |
   | `OPENAI_PRICE_INPUT_PER_1M` / `_OUTPUT_` / `OPENAI_EMBEDDING_PRICE_PER_1M` | `0.10` / `0.50` / `0.02` |

3. Click **Apply** and wait for the deploy (2-4 minutes). Open
   `https://<service>.onrender.com/health`. It should return `{"status":"ok","llm_provider":"openai"}`.

   - Deploys run automatically after CI passes on `main` (`autoDeployTrigger: checksPass`).
   - To change a value later, use the service's **Environment** tab, then **Save and
     deploy**. The Blueprint asks only once.

## 2. Frontend on Vercel

1. In [vercel.com/new](https://vercel.com/new), import the GitHub repo `claim-pilot`.
2. Set **Root Directory** to `frontend`. The framework is detected as Next.js.
3. Under **Environment Variables**, add these three. They are public values, because
   `NEXT_PUBLIC_*` values end up in the browser:

   | Key | Value |
   |---|---|
   | `NEXT_PUBLIC_SUPABASE_URL` | same as `frontend/.env.local` |
   | `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | same as `frontend/.env.local` (`sb_publishable_...`) |
   | `NEXT_PUBLIC_API_URL` | `https://<service>.onrender.com` (no trailing slash) |

4. Click **Deploy**. Note the production domain, e.g. `https://claim-pilot-xyz.vercel.app`.
   That URL stays the same across deploys.

`NEXT_PUBLIC_*` values are baked into the build. After changing one, **redeploy**
(Deployments → ⋯ → Redeploy).

## 3. Connect them (CORS)

In Render, open the service's **Environment** tab, set `FRONTEND_ORIGIN` to
`https://<your-project>.vercel.app,http://localhost:3000`, and click **Save and deploy**.
Use the exact production domain, with no trailing slash. Vercel's per-commit preview URLs
are deliberately not allowed.

Optional: set Supabase → Authentication → URL Configuration → **Site URL** to the Vercel
domain. Password login works without it; it matters only for email links.

## 4. Check it

```bash
# from backend/, venv active: real logins + roles + metrics against the live API
python -m scripts.smoke_api --url https://<service>.onrender.com
```

Then, on a phone:
1. Open the Vercel URL and log in as the adjuster.
2. Create a claim and correct a field.
3. Log in as the supervisor and approve it.
4. Check the History panel and Metrics.

## Free tier: wake it up before a demo

- Render's free web service **sleeps after 15 minutes without traffic**, and the next
  request takes **about a minute**. The login page shows "Waking up the demo server…"
  meanwhile.
- **Before an interview or demo, open the site 1-2 minutes early.**
- Free usage is 750 instance hours a month. Sleeping services don't use hours.
- The free filesystem is temporary. That's fine here: all data lives in Supabase.

## Demo data on production

The live app shares the main Supabase project, so there's nothing extra to seed:
- **Logins:** they exist already.
- **Policy documents:** ingested already. Re-run `python -m scripts.ingest_policies` only
  if `data/policies/` changes.
- **Demo claims:** create them in the app, or add the 3 seeded ones with
  `python -m scripts.seed`.
- **Clear all claims:** `python -m scripts.reset_data --yes`.
