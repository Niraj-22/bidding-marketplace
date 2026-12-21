import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { useAsync, useDocumentTitle } from "../lib/hooks";
import { useToast } from "../lib/ToastContext";
import type { Order } from "../lib/types";
import { AccountShell } from "../components/AccountShell";
import { CardForm } from "../components/CardForm";
import { OrderCard } from "../components/OrderCard";
import { EmptyState, ErrorState, PageLoading } from "../components/ui";

export function WinsPage() {
  useDocumentTitle("My wins");
  const { toast } = useToast();
  const { data, error, loading, reload } = useAsync<Order[]>(() => api.myWins(), []);
  const [payingId, setPayingId] = useState<number | null>(null);

  return (
    <AccountShell title="Wins" subtitle="Auctions you have won. Pay to complete the purchase.">
      {loading && <PageLoading />}
      {error && <ErrorState message={error} onRetry={reload} />}
      {data && data.length === 0 && (
        <EmptyState title="No wins yet">
          Check <Link to="/bids">your bids</Link> or <Link to="/browse?type=auction&sort=ending_soon">find an auction closing soon</Link>.
        </EmptyState>
      )}
      {data && data.length > 0 && (
        <div className="stack">
          {data.map((o) => (
            <OrderCard key={o.id} order={o}>
              {o.status === "pending_payment" &&
                (payingId === o.id ? (
                  <div className="pay-inline">
                    <CardForm
                      idPrefix={`pay-${o.id}`}
                      submitLabel="Confirm payment"
                      busyLabel="Processing…"
                      onCancel={() => setPayingId(null)}
                      onSubmit={async (card) => {
                        await api.payOrder(o.id, card);
                        toast("Payment successful", "success");
                        setPayingId(null);
                        reload();
                      }}
                    />
                  </div>
                ) : (
                  <div className="row">
                    <button className="btn primary" onClick={() => setPayingId(o.id)}>
                      Pay now
                    </button>
                  </div>
                ))}
              {o.status === "paid" && <div className="paid-note">Paid</div>}
            </OrderCard>
          ))}
        </div>
      )}
    </AccountShell>
  );
}
