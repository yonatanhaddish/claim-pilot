# ClaimPilot AI

Human-in-the-loop auto claims assistant (portfolio project, synthetic data only). AI drafts; a human decides.

> Work in progress. See [docs/progress.md](docs/progress.md) for status and [backend/scripts.md](backend/scripts.md) to run the backend.

## Live demo

- **App:** https://claim-pilot-topaz.vercel.app (staff login) · **API:** https://claimpilot-api-o4k8.onrender.com/health
- Frontend: Vercel · Backend: Render (free tier) · Database and login: Supabase. Setup: [docs/deployment.md](docs/deployment.md).
- **The backend sleeps after 15 minutes without traffic.** The first request then takes about a minute (the login page says so). Open the site a minute or two before a demo.
