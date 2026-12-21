# Demo recording checklist (5-8 minutes)

The brief asks for: browse and search, two browser windows bidding against each other, an auction
closing, a checkout, and each AI feature. Auctions only live a few minutes after seeding, so
**re-seed right before you hit record** and follow the order below (the shortest auction is first).

## Before recording (2 min)
1. `docker compose up -d` and wait until http://localhost:8080 loads.
2. Re-seed for fresh end times: `docker compose exec api python -m app.seed --reset`
   (auctions now end in ~4 / 6 / 8 / 9.5 minutes; the clock starts now).
3. Put your Groq key in `.env` (`GROQ_API_KEY=...`) and `docker compose up -d api` so the AI features
   use the hosted model. Check http://localhost:8000/api/ai/status shows `groq`.
4. Two windows side by side: a normal one logged in as **rohit@market.dev / Buyer123!** and a private/incognito
   one logged in as **meera@market.dev / Buyer123!**. A third tab as **admin@market.dev / Admin123!**.

## Script
| Time | Show | Say |
|---|---|---|
| 0:00 | Catalogue, scroll the grid | 34 live listings, 7 categories; fixed price, auction, auction + Buy-Now |
| 0:25 | Filter by category, sort "Ending soon", keyword search "sofa" | Search, category filter and the three sorts |
| 0:50 | **AI search**: type `red leather sofa under 50k` | The model turns the sentence into filters (chips) and ranks semantically with embeddings |
| 1:10 | Stop the model (blank the key, or use the "AI unavailable" demo from the README) and repeat the search | Falls back to keyword search with a notice; the app never breaks |
| 1:40 | Open the Omega Seamaster auction (ends first) in **both windows** | Same item, two buyers; countdown comes from the server clock |
| 2:00 | **Price guidance card** on that page | Low/fair/high verdict with reasoning and the real comparable sales it was based on |
| 2:30 | Rohit bids below the minimum | Clear message stating the minimum |
| 2:45 | Rohit bids; watch Meera's window update live (no refresh) | SSE over Postgres LISTEN/NOTIFY, under a second |
| 3:10 | Meera outbids; Rohit's window shows "You've been outbid" | |
| 3:30 | Both bid the **same amount at the same time** (or show the test) | Row lock + UNIQUE(product, amount): one wins, the other gets a clean rejection |
| 4:00 | Set a max (auto-bid) as Meera, then bid manually as Rohit | Proxy bidding answers automatically up to the maximum |
| 4:30 | Bid in the last 2 minutes | Anti-sniping: end time jumps by 2 minutes |
| 5:00 | Let the auction close (or show one that has) | Server closes it; winner sees it in **My wins** with **Pay Now**; reserve logic (a no-sale example) |
| 5:30 | Pay Now with `4242 4242 4242 4242` | Mock gateway; a card ending 0002 is declined |
| 5:50 | Add a fixed-price item + a Buy-Now item to the cart, checkout, order history | Stock decreases; Buy-Now closes the auction |
| 6:30 | **Similar items** on a product page | Embeddings, works offline |
| 6:35 | Open **Assistant**, ask "a red leather sofa under 50k" | Streams word by word; every item it names is a verified real listing, shown as a card; unverified ids are never shown as links |
| 6:50 | **Watch** an auction; have the other window outbid you; open the bell | Notifications are written in the same transaction as the bid |
| 7:05 | Admin: Create a listing, paste rough notes, **Draft the listing**, then **Suggest a starting price** | Seller-side AI: it only rewords your notes; pricing is grounded in comparable sales |
| 7:30 | Terminal: `uv run pytest` | 58 tests incl. 20 simultaneous identical bids -> exactly 1 accepted |
| 7:45 | (Optional) local model: switch `LLM_PROVIDER=ollama`, repeat one AI search | Same features on an open-source model, benchmark table in the README |

## Tips
- If the auction you wanted has ended, re-seed again (takes ~15 s).
- Keep the browser zoom at 100% and the bid panel visible in both windows.
- Say out loud why SSE (one-way push, auto-reconnect) and why the row lock (simplest correct thing).
