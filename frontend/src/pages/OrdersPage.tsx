import { Link, useLocation } from "react-router-dom";
import { api } from "../lib/api";
import { useAsync, useDocumentTitle } from "../lib/hooks";
import { money } from "../lib/format";
import type { Order } from "../lib/types";
import { AccountShell } from "../components/AccountShell";
import { OrderCard } from "../components/OrderCard";
import { Banner, EmptyState, ErrorState, PageLoading } from "../components/ui";

export function OrdersPage() {
  useDocumentTitle("Orders");
  const loc = useLocation();
  const placed = (loc.state as { placed?: number; total?: number } | null) ?? null;
  const { data, error, loading, reload } = useAsync<Order[]>(() => api.orders(), []);

  return (
    <AccountShell title="Orders" subtitle="Everything you have bought, from the cart or from auction wins.">
      {placed?.placed && (
        <Banner kind="success" live>
          Payment received. Order #{placed.placed}
          {placed.total ? ` for ${money(placed.total)}` : ""} is confirmed.
        </Banner>
      )}
      {loading && <PageLoading />}
      {error && <ErrorState message={error} onRetry={reload} />}
      {data && data.length === 0 && (
        <EmptyState title="No orders yet">
          <Link to="/browse">Browse the catalogue</Link>
        </EmptyState>
      )}
      {data && data.length > 0 && (
        <div className="stack">
          {data.map((o) => (
            <OrderCard key={o.id} order={o} />
          ))}
        </div>
      )}
    </AccountShell>
  );
}
