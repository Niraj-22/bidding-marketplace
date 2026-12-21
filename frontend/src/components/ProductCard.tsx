import { Link, useLocation, useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import { useAuth } from "../lib/AuthContext";
import { useAsync } from "../lib/hooks";
import { useToast } from "../lib/ToastContext";
import { useWatch } from "../lib/WatchContext";
import type { ProductCard as Card, ProductList } from "../lib/types";
import { money, mediaUrl } from "../lib/format";
import { Countdown, URGENT_MS } from "./Countdown";

function stockLabel(stock: number | null): { text: string; cls: string } {
  if (stock === null) return { text: "", cls: "" };
  if (stock <= 0) return { text: "Out of stock", cls: "stock-out" };
  if (stock <= 5) return { text: `Only ${stock} left`, cls: "stock-low" };
  return { text: "In stock", cls: "stock-ok" };
}

/** Save or unsave a listing. Sits over the photograph; sends signed-out visitors to log in first. */
export function WatchPin({ id, title }: { id: number; title: string }) {
  const { user } = useAuth();
  const watch = useWatch();
  const { toast } = useToast();
  const nav = useNavigate();
  const loc = useLocation();
  const on = watch.has(id);
  const press = async () => {
    if (!user) return nav(`/login?next=${encodeURIComponent(loc.pathname + loc.search)}`);
    try {
      const now = await watch.toggle(id);
      toast(now ? "Added to your watchlist" : "Removed from your watchlist", "success");
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not update your watchlist", "error");
    }
  };
  return (
    <button type="button" className={`watch-pin ${on ? "on" : ""}`} aria-pressed={on} aria-label={`${on ? "Stop watching" : "Watch"} ${title}`} onClick={press}>
      <svg width="16" height="16" viewBox="0 0 24 24" fill={on ? "currentColor" : "none"} stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
        <path d="M6 3h12a1 1 0 0 1 1 1v17l-7-4-7 4V4a1 1 0 0 1 1-1z" />
      </svg>
    </button>
  );
}

export function ProductCardView({ card, feature = false }: { card: Card; feature?: boolean }) {
  const isAuction = card.listing_type !== "fixed";
  const live = isAuction && card.status === "active";
  const price = isAuction
    ? (card.bid_count > 0 ? card.current_bid : card.starting_price) ?? card.display_price
    : card.price ?? card.display_price;
  const stock = stockLabel(card.stock);
  const left = live && card.end_at ? new Date(card.end_at).getTime() - Date.now() : Infinity;

  return (
    <article className={`card ${feature ? "card-feature" : ""}`}>
      <div className="card-img">
        <Link to={`/p/${card.id}`} className="card-media" aria-label={card.title} tabIndex={-1}>
          <img src={mediaUrl(card.image)} alt="" loading="lazy" />
        </Link>
        {isAuction && <span className={`card-status ${live ? "live" : ""}`}>{live ? "Live auction" : card.status === "closed_sold" ? "Sold" : "Ended"}</span>}
        {live && (
          <span className={`card-clock ${left <= URGENT_MS ? "urgent" : ""}`}>
            <Countdown endAt={card.end_at} /> left
          </span>
        )}
        {!isAuction && stock.text && <span className={`card-clock ${stock.cls}`}>{stock.text}</span>}
        <WatchPin id={card.id} title={card.title} />
      </div>
      <Link to={`/p/${card.id}`} className="card-text">
        {card.category && <span className="card-cat">{card.category}</span>}
        <h3 className="card-title">{card.title}</h3>
        <span className="card-price">
          <strong>{money(price)}</strong>
          <span className="label">
            {isAuction ? (card.bid_count > 0 ? `${card.bid_count} ${card.bid_count === 1 ? "bid" : "bids"}` : "no bids yet") : "buy now"}
          </span>
        </span>
      </Link>
    </article>
  );
}

export function CardSkeletons({ n = 8 }: { n?: number }) {
  return (
    <div className="grid" aria-hidden="true">
      {Array.from({ length: n }, (_, i) => (
        <div className="card skeleton-card" key={i}>
          <div className="skeleton card-img" />
          <div className="card-text">
            <div className="skeleton line short" />
            <div className="skeleton line" />
          </div>
        </div>
      ))}
    </div>
  );
}

/** The four auctions that end first: a compact ledger used on the browse page. */
export function ClosingSoon() {
  const { data } = useAsync<ProductList>(
    (s) => api.products({ listing_type: "auction", sort: "ending_soon", page: 1, limit: 4 }, s),
    [],
  );
  const items = data?.items.filter((i) => i.status === "active" && i.end_at) ?? [];
  if (items.length === 0) return null; // optional section: nothing to show, nothing to say
  return (
    <section className="closing" aria-labelledby="closing-h">
      <h2 id="closing-h">Closing soon</h2>
      <div className="closing-list">
        {items.map((c) => {
          const price = (c.bid_count > 0 ? c.current_bid : c.starting_price) ?? c.display_price;
          const left = c.end_at ? new Date(c.end_at).getTime() - Date.now() : Infinity;
          return (
            <Link key={c.id} to={`/p/${c.id}`} className="closing-item">
              <span className="thumb">
                <img src={mediaUrl(c.image)} alt="" loading="lazy" />
              </span>
              <span>
                <span className="closing-title">{c.title}</span>
                <span className="closing-meta">
                  {money(price)}, {c.bid_count} {c.bid_count === 1 ? "bid" : "bids"}
                </span>
              </span>
              <span className={`closing-time ${left <= URGENT_MS ? "urgent" : ""}`}>
                <Countdown endAt={c.end_at} />
              </span>
            </Link>
          );
        })}
      </div>
    </section>
  );
}
