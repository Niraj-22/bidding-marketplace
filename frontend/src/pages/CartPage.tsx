import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, errorMessage } from "../lib/api";
import type { Cart } from "../lib/types";
import { useCart } from "../lib/CartContext";
import { useDocumentTitle } from "../lib/hooks";
import { mediaUrl, money } from "../lib/format";
import { Banner, EmptyState, PageLoading } from "../components/ui";

export function CartPage() {
  useDocumentTitle("Cart");
  const { cart, setCart, refresh } = useCart();
  const nav = useNavigate();
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);

  if (!cart) return <PageLoading label="Loading your cart…" />;

  const run = async (id: number, fn: () => Promise<Cart>) => {
    setBusyId(id);
    setError(null);
    try {
      setCart(await fn());
    } catch (e) {
      setError(errorMessage(e));
      void refresh();
    } finally {
      setBusyId(null);
    }
  };

  const hasProblem = cart.items.some((l) => l.problem);

  return (
    <div>
      <h1>Your cart</h1>
      {error && <Banner kind="error">{error}</Banner>}
      {cart.items.length === 0 ? (
        <EmptyState title="Your cart is empty">
          <Link to="/browse">Browse the catalogue</Link> to find something.
        </EmptyState>
      ) : (
        <div className="cart-layout">
          <ul className="list cart-lines">
            {cart.items.map((l) => (
              <li key={l.product_id} className={`cart-line ${l.problem ? "has-problem" : ""}`}>
                <Link to={`/p/${l.product_id}`} className="thumb">
                  <img src={mediaUrl(l.image)} alt="" />
                </Link>
                <div className="cart-info">
                  <Link to={`/p/${l.product_id}`} className="cart-title">
                    {l.title}
                  </Link>
                  <div className="muted small">
                    {money(l.unit_price)} each{l.kind === "buy_now" ? " · Buy now (auction item)" : ""}
                  </div>
                  {l.problem && (
                    <div className="problem" role="alert">
                      {l.problem}
                    </div>
                  )}
                </div>
                <div className="cart-qty">
                  {l.kind === "fixed" ? (
                    <div className="stepper" role="group" aria-label={`Quantity for ${l.title}`}>
                      <button
                        className="btn small"
                        aria-label="Decrease quantity"
                        disabled={busyId === l.product_id || l.qty <= 1}
                        onClick={() => run(l.product_id, () => api.setCartQty(l.product_id, l.qty - 1))}
                      >
                        −
                      </button>
                      <output aria-live="polite">{l.qty}</output>
                      <button
                        className="btn small"
                        aria-label="Increase quantity"
                        disabled={busyId === l.product_id || (l.stock !== null && l.qty >= l.stock) || l.qty >= 20}
                        onClick={() => run(l.product_id, () => api.setCartQty(l.product_id, l.qty + 1))}
                      >
                        +
                      </button>
                    </div>
                  ) : (
                    <span className="muted small">Qty 1</span>
                  )}
                </div>
                <div className="cart-total">
                  <strong>{money(l.line_total)}</strong>
                  <button
                    className="btn link-btn danger-text"
                    disabled={busyId === l.product_id}
                    onClick={() => run(l.product_id, () => api.removeFromCart(l.product_id))}
                  >
                    Remove
                  </button>
                </div>
              </li>
            ))}
          </ul>
          <aside className="panel summary">
            <h2>Summary</h2>
            <div className="summary-row total">
              <span>Total</span>
              <strong>{money(cart.total)}</strong>
            </div>
            {hasProblem && <Banner kind="error">Fix the items marked in red before checking out.</Banner>}
            <button className="btn primary block" disabled={hasProblem} onClick={() => nav("/checkout")}>
              Proceed to checkout
            </button>
          </aside>
        </div>
      )}
    </div>
  );
}
