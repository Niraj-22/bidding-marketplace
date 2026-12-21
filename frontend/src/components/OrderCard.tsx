import { Link } from "react-router-dom";
import type { Order } from "../lib/types";
import { dateTime, mediaUrl, money } from "../lib/format";
import { StatusBadge } from "./ui";
import type { ReactNode } from "react";

export function OrderCard({ order, children }: { order: Order; children?: ReactNode }) {
  return (
    <article className="panel order">
      <header className="order-head">
        <div>
          <strong>Order #{order.id}</strong>
          <div className="muted small">
            {dateTime(order.created_at)}
            {order.source === "auction_win" ? " · Auction win" : order.source === "cart" ? " · Cart" : ""}
          </div>
        </div>
        <div className="order-status">
          <StatusBadge status={order.status} />
          <strong>{money(order.total)}</strong>
        </div>
      </header>
      <ul className="list compact">
        {order.items.map((it) => (
          <li key={`${order.id}-${it.product_id}`} className="order-item">
            <Link to={`/p/${it.product_id}`} className="thumb small-thumb">
              <img src={mediaUrl(it.image)} alt="" />
            </Link>
            <Link to={`/p/${it.product_id}`} className="order-title">
              {it.title}
            </Link>
            <span className="muted small">
              {it.qty} × {money(it.unit_price)}
            </span>
          </li>
        ))}
      </ul>
      {order.paid_at && <div className="muted small">Paid {dateTime(order.paid_at)}</div>}
      {children}
    </article>
  );
}
