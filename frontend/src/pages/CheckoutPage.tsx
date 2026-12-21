import { Link, useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import { useCart } from "../lib/CartContext";
import { useDocumentTitle } from "../lib/hooks";
import { money } from "../lib/format";
import { CardForm } from "../components/CardForm";
import { Banner, EmptyState, PageLoading } from "../components/ui";

export function CheckoutPage() {
  useDocumentTitle("Checkout");
  const { cart, refresh } = useCart();
  const nav = useNavigate();

  if (!cart) return <PageLoading />;
  if (cart.items.length === 0) {
    return (
      <EmptyState title="Nothing to check out">
        <Link to="/browse">Browse the catalogue</Link>
      </EmptyState>
    );
  }
  const problems = cart.items.filter((l) => l.problem);

  return (
    <div className="checkout">
      <h1>Checkout</h1>
      <div className="cart-layout">
        <section className="panel">
          <h2>Payment</h2>
          {problems.length > 0 && (
            <Banner kind="error">
              Some items need attention: {problems.map((p) => `${p.title} — ${p.problem}`).join("; ")}.{" "}
              <Link to="/cart">Back to cart</Link>
            </Banner>
          )}
          <CardForm
            idPrefix="checkout"
            submitLabel={`Pay ${money(cart.total)}`}
            busyLabel="Processing…"
            disabled={problems.length > 0}
            onSubmit={async (card) => {
              try {
                const res = await api.checkout(card);
                await refresh();
                nav("/orders", { state: { placed: res.order_id, total: res.total } });
              } catch (e) {
                void refresh();
                throw e;
              }
            }}
          />
        </section>
        <aside className="panel summary">
          <h2>Order</h2>
          <ul className="list compact">
            {cart.items.map((l) => (
              <li key={l.product_id} className="summary-row">
                <span>
                  {l.title} × {l.qty}
                </span>
                <span>{money(l.line_total)}</span>
              </li>
            ))}
          </ul>
          <div className="summary-row total">
            <span>Total</span>
            <strong>{money(cart.total)}</strong>
          </div>
        </aside>
      </div>
    </div>
  );
}
