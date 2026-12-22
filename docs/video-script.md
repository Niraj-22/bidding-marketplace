# Recording script: NC Marketplace demo (target 7 to 8 minutes)

The brief asks for: browse and search, two browser windows bidding against each other, an auction closing, a checkout, and each AI feature. This script covers all of them in four short takes, so you never fight the auction clocks and can redo any take on its own.

**Read the "Say" lines in your own words.** They are written to be read aloud as they are, but a natural version in your voice is better. The bold phrases are the ideas that must come across.

## Before you record (10 minutes)

1. Open https://bidding-marketplace.vercel.app once and wait for the catalogue. The free server sleeps and takes about a minute to wake.
2. Two browser windows side by side, each at 100% zoom: a normal window signed in as **Rohit** (`rohit@market.dev` / `Buyer123!`) and a **private window** signed in as **Meera** (`meera@market.dev` / `Buyer123!`). A third tab, signed in as **admin** (`admin@market.dev` / `Admin123!`).
3. Close chat apps and notifications. Hide the bookmarks bar. Test your microphone.
4. Record the whole screen with OBS Studio (free), or the Windows Snipping Tool's screen recorder (Win+Shift+R) with the microphone on. Record each take as its own file and join them in Shotcut afterwards.

**Auction clocks.** After pressing Reset demo data, four auctions end in about 4, 6, 8 and 9.5 minutes (Omega watch, signed novel, gaming laptop, mid-century armchair). The armchair and laptop have no reserve, so they can produce a real winner. Take 3 needs a fresh reset; takes 1, 2 and 4 do not.

---

## Take 1: Browse, search and AI (about 2:30)

*Reset demo data first if it is more than an hour since the last reset (so the cover shows the diamond ring).*

**1. Landing page (20 s).** Show the home page, scroll slowly.
Say: "This is NC Marketplace: fixed-price items and live auctions in one catalogue. The cover is a featured auction with its current bid and time left. Below are categories, live auctions, an Ending soon band, and the shopping assistant. Everything here is real data from the database."

**2. Browse, filter, sort (30 s).** Click Browse. Pick a category, switch Sale type to Auction, sort by Ending soon. Type "sofa" in search.
Say: "The catalogue has keyword search, a category filter, and three sorts: newest, price, and ending soon. Auction tiles show the live status, the time left on the photo, and the current bid."

**3. AI search (40 s).** Switch on "Describe it in plain words". Search: `red leather sofa under 50k`. Point at the filter chips and the badge.
Say: "This is the first AI feature. The model reads the sentence into **validated filters**, a category and a price cap, and then I rank by meaning using embeddings in Postgres. The chips show exactly what it understood. If the model is down, it falls back to rules, and then to plain keyword search, and it tells you which one ran."

**4. Shopping assistant (40 s).** Open Assistant. Ask: `a gift for someone who likes coffee`. Let it stream, then click a linked item.
Say: "The assistant streams its answer. It only sees listings retrieved from the database, and the server **verifies every item it names**. An invented item cannot appear as a link, so it can't make products up."

**5. Price check and similar items (20 s).** Open any live auction. Scroll to "Is this price fair?" and Similar items.
Say: "On an auction, the price guidance shows low, fair or high with the real comparable sales behind it. **The statistics are computed in code**; the model only explains them. Similar items use embeddings and no language model at all."

---

## Take 2: Two windows bidding (about 2:30)

Open the **Chesterfield sofa** auction (about 3 hours long) in both windows: Rohit on the left, Meera in the private window on the right.

**6. Minimum bid (20 s).** In Rohit's window, type a bid that is too low and submit.
Say: "A bid must be at least the current bid plus the minimum increment. The message states the exact minimum. This rule is enforced on the **server**, not in the browser."

**7. Live update (30 s).** Rohit places a valid bid. Look at Meera's window.
Say: "Rohit bids, and Meera's window updates without a refresh. That is server-sent events, fed by Postgres LISTEN and NOTIFY, so it works with several servers."

**8. Outbid and notification (30 s).** Meera outbids. Show Rohit's window flip to "You've been outbid", then open Rohit's bell and Notifications.
Say: "Rohit now sees he's been outbid, and the notification was written in **the same database transaction as the bid**."

**9. The concurrency guarantee (40 s).** Stay on screen or open the terminal showing `test_bidding.py`.
Say: "The hard part of this project is two equal bids at the same instant. Each bid first takes a **row lock** on the item, so bids queue and each is checked against the previous result. As a backstop the database has a **unique constraint on item and amount**. I have a test where twenty buyers bid the same amount at once and exactly one is accepted."

**10. Auto-bid (30 s).** In Meera's window open "Set a maximum", enter a max above the current bid, save. Then have Rohit bid manually below that max.
Say: "This is proxy bidding. Meera sets a private maximum and the system bids for her in minimum steps, up to that number, in the same transaction."

---

## Take 3: Anti-sniping, closing and paying (about 3 minutes)

*Press Reset demo data on the admin tab first. Start recording within a minute.*

**11. Anti-sniping (40 s).** Open the **Omega watch** (ends first). When under 2 minutes remain, Rohit bids.
Say: "If someone bids in the last two minutes, the auction is extended by two minutes. Watch the clock jump. It happens on the server and every viewer's clock moves together."

**12. Closing (60 to 90 s).** Open the **mid-century armchair** (no reserve, ends at about 9.5 minutes). Have Rohit bid while there is time, then wait for it to end while you explain.
Say: "The **server** closes the auction, never the browser. A background task sweeps every second, and any bid or page view also closes an expired auction, so correctness never depends on the timer. If the reserve is met, the highest bid wins and a pending order is created. Reserve not met means no sale."

**13. Wins and Pay now (30 s).** As Rohit, open Wins and press Pay now with `4242 4242 4242 4242`.
Say: "The winner finds the item under Wins and pays with a mock gateway. A card ending 0002 is declined, to show the failure path."

*If you run short of time on the closing, record Take 3 twice: once for anti-sniping, once for the armchair after another reset.*

---

## Take 4: Checkout, seller side and tests (about 1:30)

**14. Checkout (30 s).** As Rohit, add a fixed-price item to the cart, check out with the test card, then open Orders.
Say: "Checkout is all-or-nothing. Stock is reduced in the same transaction as the order, with a conditional update, so the last item can only be sold once. A test has ten buyers racing for one item."

**15. Seller assistant (40 s).** Admin tab: My listings, then New listing. Paste: `old teak side table, two drawers, some scratches on top, bought in the 1990s`. Press Draft the listing. Continue to Pricing and press Suggest a starting price.
Say: "The listing assistant drafts the title, description, category and tags from rough notes, and it is told never to add a detail the seller didn't write. The price suggestion comes from comparable sales, with the numbers computed in code."

**16. Tests and honest close (20 s).** In a terminal: `cd backend` then `uv run pytest`. Show the pass count.
Say: "Seventy-eight tests pass against a real database, including the concurrent-bid tests. Not done: the formal hosted-model benchmark rows, a test with the network fully off, magic-link login, and browser end-to-end tests. Those are in the README as next steps. Thank you."

---

## Tips

- If something fails on camera, say so and show the fallback. It demonstrates the design.
- Say **why** at each choice (why a row lock, why server-sent events). That is what is scored.
- Keep each take under 3 minutes. Join them in Shotcut and trim pauses, so the final video is 5 to 8 minutes.
- The full explainer with diagrams, Q&A and glossary is at https://nc-marketplace-guide.vercel.app (chapters 19 and 20 are made for this).
