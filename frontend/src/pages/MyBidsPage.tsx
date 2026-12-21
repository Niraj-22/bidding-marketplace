import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { useAsync, useDocumentTitle } from "../lib/hooks";
import { mediaUrl, money } from "../lib/format";
import type { MyBid } from "../lib/types";
import { Countdown } from "../components/Countdown";
import { EmptyState, ErrorState, PageLoading, StatusBadge } from "../components/ui";

/** Normalise the server's status into leading/outbid/won/lost. */
function bidStatus(b: MyBid): string {
  const s = b.status.toLowerCase();
  if (["won", "lost", "leading", "outbid"].includes(s)) return s;
  return b.leading ? "leading" : "outbid";
}

export function MyBidsPage() {
  useDocumentTitle("My bids");
  const { data, error, loading, reload } = useAsync<MyBid[]>(() => api.myBids(), []);

  return (
    <div>
      <h1>My bids</h1>
      {loading && <PageLoading />}
      {error && <ErrorState message={error} onRetry={reload} />}
      {data && data.length === 0 && (
        <EmptyState title="You haven't bid on anything yet">
          <Link to="/?type=auction">Browse auctions</Link>
        </EmptyState>
      )}
      {data && data.length > 0 && (
        <ul className="list stack">
          {data.map((b) => {
            const st = bidStatus(b);
            const open = st === "leading" || st === "outbid";
            return (
              <li key={b.product_id} className="panel bid-row">
                <Link to={`/p/${b.product_id}`} className="thumb">
                  <img src={mediaUrl(b.image)} alt="" />
                </Link>
                <div className="bid-info">
                  <Link to={`/p/${b.product_id}`} className="cart-title">
                    {b.title}
                  </Link>
                  <div className="muted small">
                    Your best bid {money(b.my_best)} · Current {money(b.current_bid)}
                    {open && b.end_at && (
                      <>
                        {" "}· Ends in <Countdown endAt={b.end_at} />
                      </>
                    )}
                  </div>
                </div>
                <StatusBadge status={st} />
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
