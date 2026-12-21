import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { useAsync } from "../lib/hooks";
import type { ProductCard as Card, ProductList } from "../lib/types";
import { money, mediaUrl } from "../lib/format";
import { Countdown, URGENT_MS } from "./Countdown";

function stockLabel(stock: number | null): { text: string; cls: string } {
  if (stock === null) return { text: "", cls: "" };
  if (stock <= 0) return { text: "Out of stock", cls: "stock-out" };
  if (stock <= 5) return { text: `Only ${stock} left`, cls: "stock-low" };
  return { text: "In stock", cls: "stock-ok" };
}

export function ProductCardView({ card }: { card: Card }) {
  const isAuction = card.listing_type !== "fixed";
  const live = isAuction && card.status === "active";
  const price = isAuction
    ? (card.bid_count > 0 ? card.current_bid : card.starting_price) ?? card.display_price
    : card.price ?? card.display_price;
  const stock = stockLabel(card.stock);

  return (
    <article className="card">
      <Link to={`/p/${card.id}`} className="card-link" aria-label={card.title}>
        <div className="card-img">
          <img src={mediaUrl(card.image)} alt="" loading="lazy" />
          {isAuction && <span className={`ribbon ${live ? "live" : ""}`}>{live ? "Live auction" : card.status === "closed_sold" ? "Sold" : "Ended"}</span>}
        </div>
        <div className="card-body">
          {card.category && <div className="card-cat">{card.category}</div>}
          <h3 className="card-title">{card.title}</h3>
          <div className="card-price">
            <strong>{money(price)}</strong>
            {isAuction && <span className="label">{card.bid_count > 0 ? "current bid" : "starting bid"}</span>}
          </div>
          {isAuction ? (
            <div className="card-meta">
              <span>
                {card.bid_count} {card.bid_count === 1 ? "bid" : "bids"}
              </span>
              {live ? (
                <span className="chip-time">
                  <Countdown endAt={card.end_at} /> left
                </span>
              ) : (
                <span>{card.status === "closed_sold" ? "Sold" : "Ended"}</span>
              )}
            </div>
          ) : (
            <div className="card-meta">
              <span className={stock.cls}>{stock.text}</span>
              <span>Buy now</span>
            </div>
          )}
        </div>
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
          <div className="card-body">
            <div className="skeleton line short" />
            <div className="skeleton line" />
            <div className="skeleton line short" />
          </div>
        </div>
      ))}
    </div>
  );
}

/** The four auctions that end first: a compact ledger, not another grid of cards. */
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
                  {money(price)} · {c.bid_count} {c.bid_count === 1 ? "bid" : "bids"}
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
