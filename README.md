# Catalogue + Bidding Marketplace with AI

A catalogue where some items sell at a fixed price and others by auction, with live bidding and AI
features that help buyers and sellers. Built for correctness first: **the bidding rules are enforced
on the server inside one database transaction, and the tests prove it under concurrency.**

- **Backend:** Python 3.13, FastAPI, psycopg 3 (plain SQL, no ORM), Postgres 17 + pgvector
- **Frontend:** React + Vite + TypeScript, plain CSS, mobile-first
- **Realtime:** Server-Sent Events fed by Postgres `LISTEN/NOTIFY`
- **AI:** provider interface (Groq hosted by default, Ollama / any OpenAI-compatible server by config), local embeddings

## Run it

Needs Docker with Compose. One command:

```bash
cp .env.example .env          # optional: only needed to add an AI key
docker compose up --build
```

Open **http://localhost:8080** (API docs at http://localhost:8000/docs).
The first start creates the schema and seeds the demo data automatically.

| Role | Email | Password |
|---|---|---|
| Admin / seller | `admin@market.dev` | `Admin123!` |
| Buyer | `rohit@market.dev` | `Buyer123!` |
| Buyer | `meera@market.dev` | `Buyer123!` |

**Auctions end 4, 6, 8 and 9.5 minutes after seeding** so you can test the live flow immediately.
Re-seed for fresh timings any time: `docker compose exec api python -m app.seed --reset`.

**AI features:** with no key the app still runs and every AI feature falls back (see
[AI features](#ai-features)). To use the hosted model put `GROQ_API_KEY=...` in `.env` and run
`docker compose up -d api`. Semantic search and similar items need no key (local embeddings).

**Tests** (need the database container; the suite creates its own `marketplace_test` database):

```bash
docker compose up -d db
cd backend && uv sync && uv run pytest        # 79 tests, ~25 s
# or, without installing anything locally:
docker compose run --rm -e TEST_ADMIN_DATABASE_URL=postgresql://marketplace:marketplace@db:5432/postgres api pytest
```

**Development without Docker for the app** (database still in Docker): `docker compose up -d db`, then
`cd backend && uv sync && uv run python -m app.seed --reset`, run the API from the compose container or with
`uvicorn app.main:app` (Windows needs the selector event loop for psycopg async; the container avoids this), and
`cd frontend && npm install && npm run dev` (Vite proxies `/api` and `/media` to :8000).

## Photographs

Product pictures are real, openly licensed photographs from Wikimedia Commons (CC0, public domain, CC BY, CC BY-SA), self-hosted in
`frontend/public/photos` and credited one by one on the site's **/credits** page. `scripts/photo_picks.json` lists the chosen files and
`scripts/fetch_photos.py` downloads them. They show similar real objects, not the exact seeded items, because the listings are demo data.
A listing without a photo falls back to a generated placeholder. The home-page cover is an editor's pick (a `featured` flag on the listing).

## Hosted demo

Vercel (React app) + Render (API container) + Neon (Postgres/pgvector), because the API needs a background closer, a long-lived
`LISTEN` connection and a local embedding model that serverless functions cannot provide. Steps: [docs/deploy.md](docs/deploy.md).
**Live demo: https://bidding-marketplace.vercel.app** (API: https://marketplace-api-o9ex.onrender.com). The free API host sleeps when idle, so the first load can take about a minute. Same seeded accounts as above; on the live site an admin can press **Reset demo data** on the Sell page to restart the short-lived auctions.

## Architecture

```
 Browser (React SPA)
   |  fetch /api/*  (httpOnly cookie)           EventSource /api/products/:id/events
   v                                                         ^
 nginx :8080  -- proxies /api, /media --> FastAPI :8000 ---- | SSE stream
                                            |    \          |
                      routers (HTTP only)   |     \   Broadcaster  <-- LISTEN product_events
                      services (rules)  ----+      \          ^
                      ai/ (providers)       |       closer    |  NOTIFY on commit
                                            v        task     |
                                       Postgres 17 + pgvector  (row locks, constraints)
```

- `routers/` only translate HTTP; **all rules live in `services/`** (`bidding.py`, `closing.py`,
  `checkout.py`, `catalogue.py`, `admin.py`).
- The database is the final authority: CHECK / UNIQUE constraints encode the invariants, so a bug in
  application code cannot corrupt the data.
- `ai/` depends on two small interfaces (`LLMProvider`, `EmbeddingProvider`); features never import a vendor.

## Data model

```
users(id, email unique, name, password_hash, role in buyer|admin)
categories(id, name)
products(id, seller_id, category_id, title, description, specs jsonb, tags[],
         listing_type in fixed|auction|auction_buy_now,
         price, stock CHECK >= 0,                                   -- fixed price
         starting_price, reserve_price, min_increment, buy_now_price, start_at, end_at,  -- auctions
         current_bid, leader_id, bid_count, status in active|closed_sold|closed_unsold,
         embedding vector(384))
product_images(product_id, url, position)
bids(id, product_id, bidder_id, amount, is_proxy, created_at,  UNIQUE(product_id, amount))
proxy_bids(product_id, bidder_id, max_amount)
cart_items(user_id, product_id, qty)
orders(id, buyer_id, source cart|auction_win, status pending_payment|paid, total, auction_product_id UNIQUE)
order_items(order_id, product_id, qty, unit_price)
```

Constraints worth noting (all in [`backend/schema.sql`](backend/schema.sql)):
`products_fixed_shape` / `products_auction_shape` tie the columns to the listing type
(a fixed item cannot have a reserve; an auction must have an end after its start),
`products_leader_matches_bid` (a bid exists iff a leader exists), `reserve >= starting price`,
`buy-now > starting price`, `stock >= 0`, `bids UNIQUE(product_id, amount)`,
`orders.auction_product_id UNIQUE` (one order per won auction). Money is whole rupees in integer
columns (no floats). The trade-off: no paise; fine for this scope.

## How concurrent bids are handled

`services/bidding.py::place_bid` runs in a single transaction:

1. `SELECT ... FROM products WHERE id = $1 FOR UPDATE` — all bids on one item queue behind this row
   lock. Each waiting bid then sees the state the previous one committed and is validated against it.
2. The end time is compared with the **database clock** (`clock_timestamp()`) *after* the lock is
   held, never the browser's clock and never the transaction start time. An expired auction is
   closed on the spot, and the bid is rejected with `auction_closed`.
3. The rule: `amount >= current_bid + min_increment` (or `>= starting_price` for the first bid). Otherwise
   a 422 whose message states the minimum, e.g. *"Your bid must be at least Rs 29000 (current bid Rs 28500 + minimum increment Rs 500)"*.
4. Insert into `bids`. **`UNIQUE (product_id, amount)` is a backstop**: even if some future code path
   forgot the lock, two equal bids cannot both be stored.
5. Anti-sniping: if the remaining time is <= 2 minutes, `end_at += 2 minutes`.
6. Update `current_bid / leader_id / bid_count / end_at` and `pg_notify(...)`. NOTIFY is delivered
   only if the transaction commits, so listeners never see a bid that was rolled back.

**Evidence** ([`backend/tests/test_bidding.py`](backend/tests/test_bidding.py)): 20 buyers submit the same
amount simultaneously and exactly one is accepted; 20 different amounts in random order always leave a
strictly increasing stored sequence with state matching the last bid; a bid racing the closer is either
before the close or rejected; closing the same auction five times in parallel creates one order.

Why a pessimistic row lock rather than optimistic versioning or a serializable retry loop: bids on a
hot item are exactly the contended case, the critical section is a few indexed statements, and a lock
gives a deterministic order with no retry storms. Only bidders on the *same* item contend.

**Closing.** The server decides. A background task sweeps due auctions every second using
`FOR UPDATE SKIP LOCKED` (several API processes can share the work without double-closing), and the same close logic
runs lazily on any bid or page read, so correctness never depends on the sweep having run yet. Closing:
highest bid wins **if the reserve is met**, otherwise no sale; the winner gets a pending order shown under
**My wins** with a **Pay Now** button (mock gateway).

**Proxy bidding (bonus).** A buyer stores a private maximum; the engine bids for them in minimum increments.
It is resolved in closed form from the two highest maxima in the same transaction as the triggering bid
(no per-increment loop), and the final price is `min(winner_max, runner_up_max + increment)`. Equal
maxima go to whoever set theirs first. Tests cover proxy vs manual bids, two proxies, and ties.

**No overselling.** Checkout locks the product rows (in id order, so concurrent checkouts cannot
deadlock) and does `UPDATE ... SET stock = stock - qty WHERE stock >= qty`; zero rows updated means
"out of stock" and the whole checkout rolls back. `CHECK (stock >= 0)` is the backstop. A test has 10 buyers racing for the last item.
Buy-Now purchases go through the same transaction and close the auction, so a Buy-Now and a bid at the
same instant are serialised by the same row lock.

## Real-time updates

SSE (`GET /api/products/:id/events`). The API holds one dedicated Postgres connection `LISTEN`ing on a
channel; every committed bid or close `NOTIFY`s it, and an in-process broadcaster fans the event out to
the subscribed browsers. Why SSE over WebSockets: updates flow one way (the bid itself is a normal POST),
`EventSource` reconnects by itself, and it passes through plain HTTP proxies. Why `LISTEN/NOTIFY` under it:
it keeps working when several API workers run behind a load balancer (an in-memory pub/sub would only reach
clients on the same worker) with no extra infrastructure. The client falls back to polling every 2 s if the stream drops.

## AI features

Five features, each visible in the UI and driven by live catalogue data:

| Feature | How it works | When the model is down |
|---|---|---|
| **Natural-language search** ("red leather sofa under 50k") | LLM -> validated JSON filters (category, price range, listing type) + the descriptive remainder; the remainder is embedded and ranked by cosine distance in pgvector, filters applied in SQL | filters read by rules (regex for `under 50k`, `2 lakh`...), semantic ranking kept; if embeddings fail too: keyword search. A notice says which path ran |
| **Price & bid guidance** (buyer: "is this bid low/fair/high?"; seller: suggested starting price) | Comparable finished auctions and fixed-price items are fetched by embedding similarity; **median / quartiles are computed in code**; the LLM judges using only those rows and must cite real comparable ids | verdict computed by rule from the same statistics and labelled "computed from comparable sales" |
| **Shopping assistant** (streaming chat) | Retrieval-augmented generation: the question is embedded, the closest *active* listings are fetched, and only those (with their ids) are given to the model, which must cite them as `[#12]`. The answer streams token by token over server-sent events. At the end the server sends the retrieved cards and the ids that were *really* cited; the browser turns a `[#id]` into a link only if it is in that verified set, so an invented item cannot be presented as real | the closest matches are still returned, labelled as search-only |
| **Seller listing assistant** | Rough notes in, a draft title, description, category and tags out (validated JSON). The prompt forbids inventing materials, sizes or condition; an invented category is dropped; the seller edits everything before publishing | a plain draft built from the seller's own words, labelled as not AI |
| **Similar items** | pgvector nearest neighbours, same category first | no LLM involved; works offline |

Rules applied to every feature:

- **Provider interface, swapped by config.** Features call `LLMProvider` / `EmbeddingProvider` only.
  `LLM_PROVIDER=groq|ollama|openai_compat|none`, `EMBED_PROVIDER=fastembed|ollama|none`
  (see [`.env.example`](.env.example)). Groq, Ollama, vLLM and LM Studio all speak the OpenAI-compatible protocol, so
  they share one HTTP client and differ only by preset (base URL, default model, JSON mode).
- **Structured output, validated.** Output that drives the UI is JSON, validated with Pydantic. The schema is sent
  as a constraint where the server supports it (Ollama/vLLM compile it to a grammar), a fenced or messy reply is
  tolerated, and **one repair round** is attempted. Still invalid -> treated as unavailable. Invented categories are
  dropped, and a guidance answer that cites a comparable id we did not supply is rejected.
- **Failure never breaks a page.** Timeouts are 12 s; every feature has the fallback above; `/api/ai/status` shows
  provider, model and call statistics. AI endpoints are rate-limited per IP.
- **No hard-coded output.** Fallback text is generated from the computed statistics, with the real numbers in it.

**Models.** Chat: Groq-hosted `openai/gpt-oss-120b` (default, set `LLM_MODEL` to change) or a local
`qwen2.5:3b-instruct` via Ollama. Embeddings: `BAAI/bge-small-en-v1.5` (384-d, ONNX via fastembed, runs in the API
process and is baked into the Docker image, so it needs no key and no internet). The semantic-search distance cutoff
(0.47) was measured on this catalogue: genuine matches score <= ~0.45, unrelated queries ~0.50.

## Local LLM (bonus)

```bash
# .env:  LLM_PROVIDER=ollama
docker compose --profile local-llm up --build     # also starts Ollama and pulls qwen2.5:3b-instruct + all-minilm
```

Everything then runs without any outside service: Postgres, the API, local embeddings, and the local chat model. (The offline claim follows from the design - the embedding model is baked into the image and the chat model lives in a Docker volume - but I have not tested it with the network physically disabled.)
A small model is made reliable with: schema-constrained decoding (`response_format: json_schema`), Pydantic
validation, one repair retry, then the non-AI fallback. Model tasks are narrow (filter extraction, a three-way
verdict), which is what small models do well.

**Benchmark** (same prompts/schemas/scoring as the app; reproduce with `scripts/bench.py`):

| Backend | Model | Task | n | Valid JSON (1st try) | Valid (after repair) | p50 | p95 | Accuracy |
|---|---|---|---|---|---|---|---|---|
| ollama | `qwen2.5:3b-instruct` | parse | 10 | 100% | 100% | 5.25s | 22.24s | 55% |
| ollama | `qwen2.5:3b-instruct` | guidance | 6 | 83% | 83% | 29.76s | 43.62s | 40% |

Cold start (first call, model load): ollama: 12.5s

*Measured on a CPU-only laptop with a 3B model: format reliability is excellent, accuracy is modest, a long-prompt call
takes ~30 s (the app's 12 s timeout would fall back). Details and caveats in [docs/benchmarks.md](docs/benchmarks.md).
The hosted (Groq) and rented-GPU 7-8B rows are produced by the same script with a key / endpoint and are **not yet filled in**.*

A self-hosted model on a rented GPU is configured the same way (`LLM_PROVIDER=openai_compat`, `LLM_BASE_URL`,
`LLM_MODEL`); see [`docs/runbook-self-hosted-model.md`](docs/runbook-self-hosted-model.md).

## Tests

`cd backend && uv run pytest` — 79 tests against a real Postgres (row locks and constraints can only be
proven on a real database): increment rule, closed/not-started auctions, 20 simultaneous identical bids, mixed concurrent
bids, bid-vs-close race, anti-sniping (including repeated), reserve and closing, proxy bidding, no-oversell checkout
(10 buyers, 1 item), all-or-nothing carts, Buy-Now races, and every AI path with fake providers (valid, repaired,
invalid and unavailable output; hallucinated comparables; each fallback).

## Trade-offs and decisions

- **Plain SQL, no ORM** — the locking and constraints are the point; explicit SQL is easier to reason about and explain.
- **Row lock over optimistic concurrency** — see above. Bids on different items never contend.
- **SSE + LISTEN/NOTIFY** over WebSockets or polling — one-way push, simple, multi-worker safe. Limits: NOTIFY payloads
  are <= 8 KB (ours are small) and a dropped stream is covered by client polling.
- **Whole-rupee integers**, single currency — avoids float errors; no paise or multi-currency.
- **One role model**: `admin` is also the seller (the brief's "Admin/Seller"); no per-seller dashboards.
- **Mock payment**: a card ending `0002` is declined, anything else succeeds; no gateway, no real emails (logged to the console).
- **Auth**: argon2 password hashes, JWT in an httpOnly `SameSite=Lax` cookie. State-changing calls are JSON-only
  POST/PUT/DELETE, which with Lax cookies covers CSRF for this scope; a production app would add CSRF tokens, rate limiting on login, and email verification.
- **Placeholder pictures** are generated SVGs so the demo works offline; sellers can paste real image URLs.
- **Embeddings in-process** (fastembed) rather than an API: no key, offline, fast for a catalogue this size. At large scale
  they would move to a worker.
- **Not built**: image-based listing assistant (photo to listing), email, real payments, shipping.

## With one more week

1. An image-to-listing assistant for sellers using a vision model (the text version already exists), and conversation memory for the shopping assistant beyond the last few turns.
2. Proper async job queue for embeddings and the closer (so the API can scale to many workers with no sweep contention).
3. Seller dashboards, edit history/audit log, and automated payout logic.
4. Observability: tracing of bid latency and AI call latency/cost, with alerts when fallbacks are used.
5. Load test the hot-item path (hundreds of bidders on one item) and add a bid-rate limiter per user.
6. Playwright end-to-end tests for the two-window live-update flow (today this is covered by API tests and a manual demo).

## Project layout

```
backend/app/   routers/ (HTTP)  services/ (rules)  ai/ (providers, features)  realtime.py  closer.py  seed.py
backend/schema.sql   backend/tests/
frontend/src/  pages/  components/  lib/
scripts/bench.py     docs/ (api.md, deploy.md, benchmarks.md, runbook-self-hosted-model.md)
docker-compose.yml   .env.example
```
