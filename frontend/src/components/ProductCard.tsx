import { Link } from "react-router-dom";
import type { ProductCard as Card } from "../lib/types";
import { money, mediaUrl } from "../lib/format";
import { Countdown } from "./Countdown";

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
          {isAuction && <span className="ribbon">Auction</span>}
        </div>
        <div className="card-body">
          {card.category && <div className="muted small">{card.category}</div>}
          <h3 className="card-title">{card.title}</h3>
          <div className="card-price">
            {isAuction && <span className="label">{card.bid_count > 0 ? "Current bid" : "Starting at"}</span>}
            <strong>{money(price)}</strong>
          </div>
          {isAuction ? (
            <div className="card-meta">
              <span>
                {card.bid_count} {card.bid_count === 1 ? "bid" : "bids"}
              </span>
              {live ? (
                <span className="chip-time">
                  ⏱ <Countdown endAt={card.end_at} />
                </span>
              ) : (
                <span className="muted">{card.status === "closed_sold" ? "Sold" : "Ended"}</span>
              )}
            </div>
          ) : (
            <div className="card-meta">
              <span className={stock.cls}>{stock.text}</span>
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
