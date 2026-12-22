# Hosted demo: Vercel (frontend) + Render (API) + Neon (database)

Why split: the API needs things serverless cannot give it: a background task that closes auctions at
their end time, a long-lived Postgres `LISTEN` connection that feeds live bid updates, and a local embedding
model. So the React app goes on Vercel and the API runs as a normal container. Vercel proxies `/api` and
`/media` to the API, which keeps everything same-origin (the login cookie works, no CORS).

```
browser -> Vercel (static React app, rewrites /api + /media) -> Render (FastAPI container) -> Neon (Postgres + pgvector)
```

## 1. Database: Neon (free)
1. Create a project at neon.com (any region near you).
2. Open **Connect** and copy the **direct** connection string. Turn **"Connection pooling" OFF**: the host must
   *not* contain `-pooler`. Pooled (pgbouncer) connections do not support `LISTEN/NOTIFY`, so live bids would silently never arrive.
3. It looks like `postgresql://USER:PASSWORD@ep-xxxx.REGION.aws.neon.tech/neondb?sslmode=require`. The schema
   enables the `vector` extension itself on first start.

Keep this string secret: it goes only into Render's dashboard, never into the repo.

## 2. API: Render (free)
1. Render dashboard -> **New -> Blueprint** -> connect the GitHub repo `Niraj-22/bidding-marketplace`. It reads `render.yaml`.
2. When asked, set `DATABASE_URL` (the Neon direct string) and, optionally, `GROQ_API_KEY`. Everything else is preset.
3. Deploy. The first start builds the image (embedding model baked in), creates the schema and seeds the demo catalogue.
4. Check `https://<your-service>.onrender.com/api/health` returns `{"ok":true}` and `/api/products` lists 34 items.
   `/api/health` is liveness only and never touches the database, so a slow database cannot get a healthy API restarted by the
   host's health check. `/api/ready` also proves the database answers; use it when you want that.

Free-plan behaviour to know: the service sleeps after ~15 minutes without traffic and takes about a minute to wake;
it has 512 MB RAM (the embedding model fits, but tightly). While asleep the auction closer is paused, but every bid and
page read also closes an expired auction, so results stay correct. Before a demo or a grader's visit, open the site once to wake it
(or point a free uptime pinger at `/api/health`).

## 3. Frontend: Vercel (free)
1. Edit `frontend/vercel.json` and replace `REPLACE-WITH-YOUR-API-HOST.onrender.com` (twice) with your Render host.
2. From `frontend/`: `npx vercel` (log in, accept the defaults; project root is `frontend`), then `npx vercel --prod`.
   Or import the repo in the Vercel dashboard with **Root Directory = `frontend`**.
   **Gotcha:** if the project is connected to the GitHub repo (the CLI does this when linking), every push triggers a build
   from the repo root, where there is no `package.json`, and fails with `ENOENT .../package.json`. Fix: set the project's Root Directory
   to `frontend` (`npx vercel project update <name> --root-directory frontend`, or Settings -> General), then redeploy.
3. Open the Vercel URL and log in with the seeded accounts (see the README).

## 4. After deploying
- Demo auctions end 4-10 minutes after seeding. To refresh them: log in as `admin@market.dev`, go to
  **Sell** and press **Reset demo data** (enabled by `ALLOW_RESEED=true`; it wipes all data, so use it only on a demo server).
- **Live updates through Vercel:** the browser opens the SSE stream through the Vercel rewrite. If the platform
  cuts long-lived streams, the page automatically falls back to polling every 2 seconds (still within the brief's
  "within 2 seconds"). Check the green "Live" dot on an auction page.
- Rotate `JWT_SECRET` or the seeded passwords if you keep this server up beyond the review period.
