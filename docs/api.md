# API reference

Base path `/api`. JSON in/out. Auth is an httpOnly cookie named `session` set by signup/login (send
`credentials: "include"`). All timestamps are ISO-8601 UTC. Money is whole rupees (integers).

Errors always look like `{"error": {"code": "...", "message": "human readable", ...extra}}`
with the HTTP status: 401 not logged in, 403 not allowed, 404, 409 state conflict (auction ended,
out of stock), 422 rule violation (bid too low, bad input), 429 AI rate limit.

## Auth
| | |
|---|---|
| `POST /auth/signup` `{email,name,password(>=8)}` | 201 `{id,email,name,role}` and sets cookie (role is always `buyer`) |
| `POST /auth/login` `{email,password}` | `{id,email,name,role}` |
| `POST /auth/logout` | 204 |
| `GET /auth/me` | `{id,email,name,role}` or 401 |

| `PATCH /auth/me` `{name}` | updated user |
| `POST /auth/password` `{current_password,new_password(>=8)}` | 204, or 422 `wrong_password` |

## Notifications and watchlist (login required)
`GET /notifications` -> `{items:[{id,kind,message,product_id,image,created_at,read_at}],unread}`; kinds: `outbid`, `won`, `lost`, `listing_sold`, `listing_unsold`. Written in the same transaction as the bid or the close that caused them.
`GET /notifications/unread-count` -> `{unread}`; `POST /notifications/read` `{ids?}` (no ids = mark all) -> 204
`GET /watchlist` -> `[card]`; `PUT /watchlist/{id}` / `DELETE /watchlist/{id}` -> 204 (you cannot watch your own listing)

## Catalogue
`GET /categories` -> `[{id,name,active_count}]`

`GET /products?q=&category=<id>&listing_type=fixed|auction&min_price=&max_price=&sort=newest|price_asc|price_desc|ending_soon&status=active|ended&page=1&limit=24`
-> `{items:[card], total, page, limit}`. `card` = `{id,title,listing_type,price,buy_now_price,starting_price,current_bid,bid_count,end_at,status,stock,category,display_price,image}`.
`listing_type` of a card is `fixed | auction | auction_buy_now`. `q` is keyword search.

`GET /products/{id}` -> product page payload (optional auth adds `is_leading`, `my_max_bid`, `is_winner`):
```
{id,title,description,specs{},tags[],category,category_id,listing_type,
 phase: "fixed"|"scheduled"|"live"|"ended", status: "active"|"closed_sold"|"closed_unsold",
 images[],stock,price,server_time,created_at,
 // auctions only:
 starting_price,min_increment,buy_now_price,buy_now_available,start_at,end_at,current_bid,bid_count,
 min_next_bid,leader (masked name or null),is_leading,has_reserve,reserve_met(bool|null),my_max_bid,is_winner,
 can_edit, reserve_price (only for the owning admin)}
```
Use `server_time` to compute `offset = server_time - Date.now()` and count down to `end_at` with that offset.
The server, not the browser, ends the auction.

`GET /products/{id}/bids` -> `[{id,amount,bidder:"R***t",is_proxy,at}]` highest first.

`GET /products/{id}/events` -> **SSE** stream. Event name `update`, JSON data:
`{product_id,status,current_bid,bid_count,end_at,extended?,new_bids?:[{amount,bidder,is_proxy,at}],bought_now?}`.
`status` becomes `closed_sold`/`closed_unsold` when the auction closes. Reconnects automatically
(EventSource). Fall back to polling `GET /products/{id}` every 2 s if the stream errors.

## Bidding (login required)
`POST /products/{id}/bids` `{amount}` -> `{accepted:true,leading,your_bid,auto_outbid,current_bid,min_next_bid,bid_count,end_at,extended}`
Rejections: 422 `bid_too_low` (message states the minimum, extra `min_bid`), 409 `auction_closed`, 409 `auction_not_started`, 422 `already_leading`, 403 `own_listing`.

`PUT /products/{id}/proxy` `{max_amount}` (proxy bidding): stores a private max; if not leading, bids the minimum now and the server then raises the bid in increments up to the max. Same errors.

`GET /me/bids` -> `[{product_id,title,status,end_at,current_bid,my_best,leading,image}]`
`GET /me/wins` -> orders from won auctions `[{id,status:"pending_payment"|"paid",total,created_at,paid_at,items[{product_id,title,qty,unit_price,image}]}]`
`POST /orders/{id}/pay` `{card_number}` -> "Pay Now" for a win.

## Cart / checkout / orders (login required)
`GET /cart` -> `{items:[{product_id,title,image,kind:"fixed"|"buy_now",unit_price,qty,line_total,stock,problem|null}],total}`
`POST /cart` `{product_id,qty}` (fixed price items, or an `auction_buy_now` item to Buy-Now; auction-only items give 422 `bid_only`) -> cart
`PUT /cart/{product_id}` `{qty}` (0 removes) -> cart; `DELETE /cart/{product_id}` -> cart
`POST /checkout` `{card_number}` -> `{order_id,total,status:"paid"}`. Mock gateway: `4242 4242 4242 4242` succeeds; a number ending `0002` is declined (402). Out of stock -> 409 and nothing is changed.
`GET /orders` -> all orders (same shape as wins, plus `source:"cart"|"auction_win"`).

## Admin / seller (role `admin`)
`GET /admin/products` -> own listings
`POST /admin/products` / `PUT /admin/products/{id}` body:
```
{title,description,category_id,specs{string:string},tags[],images[],listing_type:"fixed"|"auction"|"auction_buy_now",
 price,stock (fixed) | starting_price,reserve_price?,min_increment,buy_now_price?,start_at,end_at (auctions)}
```
-> product payload. Once an auction has bids, pricing/type/start fields can no longer change (409 `bids_exist`).

## AI (all degrade gracefully, never break the page)
`GET /ai/status` -> `{llm:{provider,model},embeddings:{provider,model},stats}`

`POST /ai/search` `{q}` -> `{mode:"semantic"|"keyword", understood_by:"ai"|"rules", notice|null, interpreted:{keywords,category,min_price,max_price,listing_type}, items:[card (+dist)], total}`
Show `interpreted` as filter chips; show `notice` as a small banner when present.

`GET /products/{id}/similar` -> `[card]`

`GET /products/{id}/guidance` (auctions) ->
`{verdict:"low"|"fair"|"high"|null, source:"ai"|"statistics"|"none", reasoning:[string], suggested_max_bid, current_price, comparables:[{id,title,price,kind,dist}], stats:{n,median,p25,p75,min,max}}`
Always show the reasoning and the comparables; label `source:"statistics"` as "computed from comparable sales".

`POST /ai/chat` `{messages:[{role,content}]}` -> **SSE stream**: `token` events `{t}` as the model writes, then one `done` `{source:"ai"|"fallback",products:[card],cited:[ids]}`. Retrieval-grounded: the model sees only the retrieved listings, and `cited` contains only ids that were really retrieved (the UI shows nothing else as a link).

`POST /admin/ai/listing` `{notes}` (admin) -> `{source:"ai"|"basic",title,description,category,category_id,tags[],specs{}}`: a draft from the seller's rough notes; never adds facts not in the notes; `basic` = rule-based fallback when the model is down.

`POST /admin/ai/pricing` `{title,description,category_id}` -> `{source, suggested_start, suggested_reserve, reasoning[], comparables[], stats}` (seller form helper)

## Pictures
Seeded products use `/media/placeholder/{id}/{n}.svg` (generated server-side, works offline).
