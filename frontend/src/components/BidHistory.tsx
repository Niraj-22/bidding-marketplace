import { money, shortTime } from "../lib/format";
import type { Bid } from "../lib/types";

export function BidHistory({ bids }: { bids: Bid[] }) {
  return (
    <section className="panel" aria-labelledby="bid-history-h">
      <h2 id="bid-history-h">Bid history</h2>
      {bids.length === 0 ? (
        <p className="muted">No bids yet. Be the first!</p>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th scope="col">Bidder</th>
                <th scope="col" className="num">
                  Amount
                </th>
                <th scope="col">Time</th>
              </tr>
            </thead>
            <tbody>
              {bids.map((b, i) => (
                <tr key={`${b.amount}-${b.at}-${b.bidder}-${i}`} className={i === 0 ? "top-bid" : ""}>
                  <td>
                    {b.bidder}
                    {b.is_proxy && (
                      <span className="tag-auto" title="Placed automatically up to the bidder's maximum">
                        auto
                      </span>
                    )}
                  </td>
                  <td className="num">{money(b.amount)}</td>
                  <td className="muted">{shortTime(b.at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
