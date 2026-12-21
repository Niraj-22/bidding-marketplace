import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { useAsync, useDocumentTitle } from "../lib/hooks";
import { dateTime, mediaUrl } from "../lib/format";
import type { Notification, NotificationList } from "../lib/types";
import { AccountShell } from "../components/AccountShell";
import { EmptyState, ErrorState, PageLoading } from "../components/ui";

const KIND: Record<Notification["kind"], { label: string; cls: string }> = {
  outbid: { label: "Outbid", cls: "badge-bad" },
  won: { label: "You won", cls: "badge-good" },
  lost: { label: "Ended", cls: "badge" },
  listing_sold: { label: "Sold", cls: "badge-good" },
  listing_unsold: { label: "Unsold", cls: "badge-warn" },
};

export function NotificationsPage() {
  useDocumentTitle("Notifications");
  const { data, error, loading, reload } = useAsync<NotificationList>(() => api.notifications(), []);
  const markAll = async () => {
    await api.markRead();
    reload();
    window.dispatchEvent(new Event("focus")); // refreshes the header badge
  };
  const open = (n: Notification) => {
    if (!n.read_at) void api.markRead([n.id]).then(() => window.dispatchEvent(new Event("focus")));
  };
  return (
    <AccountShell
      title="Notifications"
      subtitle="When you are outbid, win, lose, or one of your listings sells."
      actions={
        data && data.unread > 0 ? (
          <button className="btn" onClick={markAll}>
            Mark all as read
          </button>
        ) : undefined
      }
    >
      {loading && <PageLoading />}
      {error && <ErrorState message={error} onRetry={reload} />}
      {data && data.items.length === 0 && (
        <EmptyState title="All quiet">
          You will see updates here when an auction you are in changes. <Link to="/browse?type=auction&sort=ending_soon">Find an auction</Link>.
        </EmptyState>
      )}
      {data && data.items.length > 0 && (
        <ul className="ledger">
          {data.items.map((n) => (
            <li key={n.id} className={`note ${n.read_at ? "" : "unread"}`}>
              <span className="thumb">
                <img src={mediaUrl(n.image)} alt="" />
              </span>
              <div className="note-body">
                <p>
                  {n.product_id ? (
                    <Link to={`/p/${n.product_id}`} onClick={() => open(n)}>
                      {n.message}
                    </Link>
                  ) : (
                    n.message
                  )}
                </p>
                <span className="muted small">{dateTime(n.created_at)}</span>
              </div>
              <span className={`badge ${KIND[n.kind].cls}`}>{KIND[n.kind].label}</span>
            </li>
          ))}
        </ul>
      )}
    </AccountShell>
  );
}
