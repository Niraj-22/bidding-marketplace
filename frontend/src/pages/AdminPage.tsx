import { useState } from "react";
import { Link } from "react-router-dom";
import { api, errorMessage } from "../lib/api";
import { useAsync, useDocumentTitle } from "../lib/hooks";
import { dateTime, money } from "../lib/format";
import type { AdminListing } from "../lib/types";
import { AccountShell } from "../components/AccountShell";
import { EmptyState, ErrorState, PageLoading, StatusBadge } from "../components/ui";

const TYPE_LABEL: Record<string, string> = {
  fixed: "Fixed price",
  auction: "Auction",
  auction_buy_now: "Auction + Buy-Now",
};

export function AdminPage() {
  useDocumentTitle("My listings");
  const { data, error, loading, reload } = useAsync<AdminListing[]>(() => api.adminProducts(), []);
  const [resetting, setResetting] = useState(false);
  const [resetMsg, setResetMsg] = useState<string | null>(null);

  async function resetDemo() {
    if (!window.confirm("Wipe all data and re-seed the demo catalogue? Live auctions will restart with fresh end times.")) return;
    setResetting(true);
    setResetMsg(null);
    try {
      await api.reseed();
      setResetMsg("Demo data reset. Auctions now end in about 4 to 10 minutes.");
      reload();
    } catch (e) {
      setResetMsg(errorMessage(e));
    } finally {
      setResetting(false);
    }
  }

  return (
    <AccountShell
      title="My listings"
      subtitle="Items you are selling, with their live bids."
      actions={
        <div className="row-actions">
          <button className="btn" type="button" onClick={resetDemo} disabled={resetting}>
            {resetting ? "Resetting…" : "Reset demo data"}
          </button>
          <Link className="btn primary" to="/admin/new">
            New listing
          </Link>
        </div>
      }
    >
      {resetMsg && <p role="status" className="muted">{resetMsg}</p>}
      {loading && <PageLoading />}
      {error && <ErrorState message={error} onRetry={reload} />}
      {data && data.length === 0 && (
        <EmptyState title="No listings yet">Create your first listing to start selling.</EmptyState>
      )}
      {data && data.length > 0 && (
        <div className="table-wrap panel flush">
          <table className="table admin-table">
            <thead>
              <tr>
                <th scope="col">Title</th>
                <th scope="col">Type</th>
                <th scope="col">Status</th>
                <th scope="col" className="num">
                  Price / bid
                </th>
                <th scope="col" className="num">
                  Bids
                </th>
                <th scope="col">Ends</th>
                <th scope="col">
                  <span className="sr-only">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {data.map((p) => {
                const auction = p.listing_type !== "fixed";
                const price = auction ? (p.bid_count > 0 ? p.current_bid : p.starting_price) : p.price;
                return (
                  <tr key={p.id}>
                    <td data-label="Title">
                      <Link to={`/p/${p.id}`}>{p.title}</Link>
                    </td>
                    <td data-label="Type">{TYPE_LABEL[p.listing_type] ?? p.listing_type}</td>
                    <td data-label="Status">
                      <StatusBadge status={p.status} />
                    </td>
                    <td className="num" data-label="Price / bid">
                      {money(price)}
                    </td>
                    <td className="num" data-label="Bids">
                      {auction ? p.bid_count : "—"}
                    </td>
                    <td data-label="Ends">{auction ? dateTime(p.end_at) : "—"}</td>
                    <td>
                      {p.status === "active" ? (
                        <Link className="btn small" to={`/admin/${p.id}/edit`}>
                          Edit
                        </Link>
                      ) : (
                        <span className="muted small">Closed</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </AccountShell>
  );
}
