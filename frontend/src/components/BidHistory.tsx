import { money, shortTime } from "../lib/format";
import type { Bid } from "../lib/types";

export function BidHistory({ bids }: { bids: Bid[] }) {
  return (
    <section className="section" aria-labelledby="bid-history-h">
      <h2 id="bid-history-h">Bid history</h2>
      {bids.length === 0 ? (
        <p className="muted">No bids yet. The first bid sets the pace.</p>
      ) : (
        <ol className="history">
          {bids.map((b, i) => (
            <li key={`${b.amount}-${b.at}-${b.bidder}-${i}`} className={i === 0 ? "top" : ""}>
              <span className="who">
                {b.bidder}
                {b.is_proxy && (
                  <span className="tag-auto" title="Placed automatically up to the bidder's maximum">
                    auto
                  </span>
                )}
              </span>
              <span className="when">{shortTime(b.at)}</span>
              <span className="amount">{money(b.amount)}</span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
