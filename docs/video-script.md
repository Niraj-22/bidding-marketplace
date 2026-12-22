# Recording guide: NC Marketplace demo video (target 6 to 8 minutes)

The brief asks for a 5 to 8 minute screen recording that shows: browse and search, two browser windows bidding against each other, an auction closing, a checkout, and each AI feature.

You do **not** need a webcam. Screen plus your voice is enough.

The recording is split into **five clips** so you can redo any one of them without touching the others: Take 1, Take 2, Take 3a, Take 3b, Take 4. Record them in this order: 1, 2, reset, 3a, 3b, 4. Each take lists what to cover, what to click, what **not** to click, and a few lines to say. Say them in your own words. The bold phrases are the ideas that must come across, and explaining **why** each choice was made is what gets scored.

## Before you record

1. Open https://bidding-marketplace.vercel.app and click around until it is responsive. The free server and the free database both sleep when idle, so the first load can take a minute.
2. Two browser windows side by side: a normal window signed in as **Rohit** (`rohit@market.dev` / `Buyer123!`) and a **private window** signed in as **Meera** (`meera@market.dev` / `Buyer123!`). A third tab signed in as **admin** (`admin@market.dev` / `Admin123!`).
3. Set browser zoom to about 110%, hide the bookmarks bar, close chat apps, turn on Do Not Disturb, and test the microphone.
4. Record with OBS Studio, or with the Windows Snipping Tool screen recorder (Win+Shift+R) with the microphone on. Use the same resolution (1080p) for every clip. Save each clip as its own file: `take1.mp4`, `take2.mp4`, `take3a.mp4`, `take3b.mp4`, `take4.mp4`.
5. **Press "Reset demo data" off camera** (admin tab, My listings) right before Take 1, and again right before Take 3a. Live auctions that have ended disappear from the default listing, so a stale site shows fewer products and may find no sofa.

**Never show on camera:** the `.env` file, the Render, Neon or Groq dashboards, any key or connection string, or the terminal's environment.

**Auction clocks.** After a reset the four short auctions end at about 4, 6, 8 and 9.5 minutes (Omega watch, signed novel, gaming laptop, mid-century armchair). The Omega and the novel have an unmet reserve, so they end unsold. The armchair and the laptop have no reserve, so they can produce a real winner. The Chesterfield sofa runs about 3 hours, so it is safe for the two-window bidding.

---

## Take 1: Browse, search and AI (about 2:30)

**Cover:** what the product is; landing, browse, filter, sort; keyword search; AI search; the assistant; price guidance and similar items.

**Click:**
1. Landing page: scroll slowly past the featured auction, live auctions and the Ending soon band.
2. Browse: pick a category, set Sale type to Auction, sort by Ending soon.
3. Type `sofa` in the header search (it matches the Chesterfield and the red leather sofa).
4. Switch on "Describe it in plain words" and search `red leather sofa under 50k`. Point at the filter chips and the badge.
5. Open Assistant and ask `a gift for someone who likes coffee` (it should surface the Espresso Machine). Let it stream, then click a linked item.
6. On any live auction, scroll to "Is this price fair?" and then Similar items.
7. Optional, 2 seconds: the footer Credits link.

**Don't:** log in as admin yet, press Reset demo data, or open any dashboard.

**Say, roughly:**
- "NC Marketplace is a catalogue and bidding marketplace. It has 44 listings in seven categories, fixed price and live auctions. The server enforces every bidding rule, which I show in the next clips."
- "AI search turns a plain sentence into **validated filters**, a category and a price cap. Those run as SQL, and results are ranked by meaning with embeddings in Postgres. If the model is down it falls back to rules, then to plain keyword search, and the page says which one ran."
- "The assistant only sees listings retrieved from the database, and the server **verifies every item it names**, so it cannot make products up. Don't read its answer aloud. Let it stream while you talk."
- "Price guidance: the median and quartiles are **computed in code** from comparable and past sold items. The model only explains them. Similar items use embeddings and no language model, so they work offline."

**If the AI is slow or falls back,** say so: "this is the fallback I mentioned." It is part of the demo.

---

## Take 2: Two windows bidding (about 2:30)

**Cover:** the minimum-bid rule, live updates, being outbid, the concurrency guarantee, auto-bid.

**Click:** open the **Vintage Leather Chesterfield Sofa** in both windows, Rohit on the left and Meera on the right.
1. Rohit: enter a bid that is too low and submit. Read out the message with the exact minimum.
2. Rohit: place a valid bid. Look at Meera's window. It updates without a refresh.
3. Meera: outbid Rohit. Show Rohit's "You've been outbid", then open his bell and Notifications.
4. Point at the bid history. Bidder names are masked.
5. Meera: open "Set a maximum", enter a number above the current bid and save. Then have Rohit bid below that maximum and watch the system answer for Meera.
6. Optional: show `backend/tests/test_bidding.py` in the editor while you explain the concurrency test.

**Don't:** use Buy-Now, touch the armchair or the laptop, or reset the data.

**Say, roughly:**
- "A bid must be at least the current bid plus the minimum increment, and this is enforced on the **server**, not in the browser."
- "Meera's window updates with no refresh. That is server-sent events fed by Postgres LISTEN and NOTIFY. If the stream drops, the page falls back to polling every 2 seconds."
- "The hard part is two equal bids at the same instant. Each bid first takes a **row lock** on the item, so bids queue and are checked in order. As a backstop the database has a **unique constraint on item and amount**. A test fires twenty identical bids at once and exactly one is accepted."
- "Auto-bid: a private maximum, and the system raises the bid in minimum steps, in the same transaction."

---

## Take 3a: Anti-sniping (about 1:30)

**Reset first (off camera).** Start recording about **1 minute 30 seconds after the reset**. The Omega watch ends about 4 minutes after reset, and its last 2 minutes start at about 2:00.

**Cover:** what anti-sniping is, shown live; why the reserve matters.

**Click:**
1. Open the **Omega Seamaster** auction. Show the countdown.
2. Explain anti-sniping while you wait for the clock to go under 2 minutes.
3. Under 2 minutes: bid as Meera with the minimum bid. The end time jumps by 2 minutes, in both windows.
4. In Rohit's window, open the **Mid-Century Armchair** and place **one early bid**. Then leave it alone, so Rohit is the leader when it closes. Stop recording.

**Don't:** bid on the armchair in its last 2 minutes (its end time would extend), or let Meera bid on it.

**Say, roughly:**
- "If a bid lands in the last two minutes, the auction is extended by two minutes. It happens on the server, so every viewer's clock moves together."
- "The Omega has a reserve that isn't met, so when it ends it will close unsold."

---

## Take 3b: Closing, Wins and Pay now (about 1:30)

Start a **new clip** at about **8 minutes 30 seconds after the reset**, when the armchair is about a minute from closing. Use the wait to rest.

**Cover:** the server closes auctions; reserve logic; the winner's order and Pay now.

**Click:**
1. Show the armchair countdown reaching zero, and the page changing to ended.
2. Show an unsold one (the Omega) ending with "reserve not met".
3. As Rohit, open **Wins**, press **Pay now**, and pay with `4242 4242 4242 4242`.
4. Optional: show that a card ending `0002` is declined.

**Don't:** press Reset demo data, press Buy-Now on the laptop, or refresh nervously.

**Say, roughly:**
- "The **server** closes the auction, never the browser. A background task sweeps every second, and any bid or page view also closes an expired auction, so correctness never depends on the timer."
- "If the reserve is met, the highest bid wins and a pending order is created automatically. If not, there is no sale."
- "The winner pays from Wins through a mock gateway, with the failure path shown by the declined card."

---

## Take 4: Checkout, seller assistant, tests and close (about 1:30)

**Cover:** all-or-nothing checkout, the seller-side AI, the tests, an honest close.

**Click:**
1. As Rohit, add a fixed-price item to the cart, check out with the test card, open Orders.
2. Admin tab: My listings, New listing. Paste `old teak side table, two drawers, some scratches on top, bought in the 1990s`, press Draft the listing. Continue to Pricing and press Suggest a starting price.
3. Terminal: `docker compose up -d db`, then `cd backend` and `uv run pytest`. Show the pass count (78 passed).

**Don't:** show `.env`, run `env` or `printenv`, or open the Render, Neon or Groq dashboards.

**Say, roughly:**
- "Checkout is all-or-nothing. Stock is reduced in the same transaction as the order with a conditional update, so the last item can only be sold once. A test has ten buyers racing for one item."
- "The listing assistant drafts the title, description, category and tags from rough notes, and is told never to add a detail the seller didn't write. The price suggestion comes from comparable sales, with the numbers computed in code."
- "Seventy-eight tests pass against a real database, including the concurrent-bid tests."
- Honest close: "Not done: the formal hosted-model and GPU benchmark rows, a test with the network fully off, magic-link login, and browser end-to-end tests. They are listed in the README as next steps. Thank you."

---

## Joining the clips

Easiest is Shotcut: drag the five clips onto the timeline in order, trim the dead air (especially the wait in 3a), then File, Export, H.264. Or give the folder to Claude and ask it to join them with ffmpeg. Keep the final video between 5 and 8 minutes. It is too large for email, so upload it to Drive or as an unlisted YouTube link.

The full explainer with diagrams, Q&A and glossary is at https://nc-marketplace-guide.vercel.app (chapters 19 and 20 are written for this).
