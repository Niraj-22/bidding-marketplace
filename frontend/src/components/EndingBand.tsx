import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { useAsync } from "../lib/hooks";
import { mediaUrl, money } from "../lib/format";
import type { ProductList } from "../lib/types";
import { Countdown, URGENT_MS } from "./Countdown";
import { WatchPin } from "./ProductCard";

/** Auctions about to close, on a dark band so the urgency reads before the words do. */
export function EndingBand() {
  const { data } = useAsync<ProductList>(
    (s) => api.products({ listing_type: "auction", sort: "ending_soon", page: 1, limit: 4 }, s),
    [],
  );
  const items = data?.items.filter((i) => i.status === "active" && i.end_at) ?? [];
  if (items.length === 0) return null;
  return (
    <section className="band" aria-labelledby="ending-h">
      <div>
        <div className="land-head">
          <h2 id="ending-h">Ending soon</h2>
          <Link to="/browse?type=auction&sort=ending_soon">All closing auctions</Link>
        </div>
        <ul className="band-list">
          {items.map((c) => {
            const price = (c.bid_count > 0 ? c.current_bid : c.starting_price) ?? c.display_price;
            const left = c.end_at ? new Date(c.end_at).getTime() - Date.now() : Infinity;
            return (
              <li key={c.id} className="band-item">
                <Link to={`/p/${c.id}`} className="band-photo" aria-label={c.title} tabIndex={-1}>
                  <img src={mediaUrl(c.image)} alt="" loading="lazy" />
                </Link>
                <div className="band-body">
                  <span className={`band-time ${left <= URGENT_MS ? "urgent" : ""}`}>
                    <Countdown endAt={c.end_at} />
                  </span>
                  <Link to={`/p/${c.id}`} className="band-title">
                    {c.title}
                  </Link>
                  <span className="band-price">
                    {money(price)}
                    <span className="band-bids">
                      {c.bid_count} {c.bid_count === 1 ? "bid" : "bids"}
                    </span>
                  </span>
                </div>
                <WatchPin id={c.id} title={c.title} />
              </li>
            );
          })}
        </ul>
      </div>
    </section>
  );
}
