import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { useAsync, useDocumentTitle } from "../lib/hooks";
import type { ProductCard } from "../lib/types";
import { AccountShell } from "../components/AccountShell";
import { ProductCardView } from "../components/ProductCard";
import { EmptyState, ErrorState, PageLoading } from "../components/ui";

export function WatchlistPage() {
  useDocumentTitle("Watchlist");
  const { data, error, loading, reload } = useAsync<ProductCard[]>(() => api.watchlist(), []);
  return (
    <AccountShell title="Watchlist" subtitle="Items you are keeping an eye on.">
      {loading && <PageLoading />}
      {error && <ErrorState message={error} onRetry={reload} />}
      {data && data.length === 0 && (
        <EmptyState title="Nothing saved yet">
          Press Watch on any item to keep it here. <Link to="/browse">Browse the catalogue</Link>.
        </EmptyState>
      )}
      {data && data.length > 0 && (
        <div className="grid grid-account">
          {data.map((c) => (
            <ProductCardView key={c.id} card={c} />
          ))}
        </div>
      )}
    </AccountShell>
  );
}
