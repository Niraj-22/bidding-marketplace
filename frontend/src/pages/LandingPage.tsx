import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { useAsync, useDocumentTitle } from "../lib/hooks";
import { mediaUrl, money } from "../lib/format";
import type { Category, ProductList } from "../lib/types";
import { Countdown } from "../components/Countdown";
import { ClosingSoon, ProductCardView } from "../components/ProductCard";

const STEPS = [
  {
    title: "Create a free account",
    body: "Sign up with an email and password. Browsing is open to everyone; bidding and buying need an account.",
  },
  {
    title: "Place a bid",
    body: "Every auction shows its minimum next bid: the current bid plus a fixed step. Bid that or more. Or set a maximum and let auto-bid raise your offer one step at a time.",
  },
  {
    title: "Watch the clock",
    body: "The countdown runs on the server's clock. A bid in the last two minutes adds two minutes, so nobody can win with a last-second bid.",
  },
  {
    title: "Win and pay",
    body: "When time is up, the highest bid wins if it reached the seller's reserve. Winners find the item under Wins and pay from there.",
  },
];

const ASSURANCES = [
  ["The server decides", "Minimum bids, closing times and stock are enforced by the server inside a database transaction. Nothing relies on your browser being honest or fast."],
  ["Two bids can't both win", "If two people send the same amount at the same instant, exactly one is accepted and the other is told clearly to bid again."],
  ["Reserves stay hidden", "A seller's reserve price is never shown. You only see whether it has been met. Your auto-bid maximum stays private too."],
  ["Bidders stay anonymous", "Bid history shows masked names such as R***t, so bidding is visible without exposing who is bidding."],
  ["No overselling", "Stock is reduced in the same transaction as the order. If the last item is taken, the next checkout is told it is gone."],
  ["Honest about the demo", "Payments are simulated and emails are only logged. No real money moves."],
];

export function LandingPage() {
  useDocumentTitle("");
  const soon = useAsync<ProductList>((s) => api.products({ listing_type: "auction", sort: "ending_soon", limit: 1 }, s), []);
  const live = useAsync<ProductList>((s) => api.products({ listing_type: "auction", sort: "newest", limit: 4 }, s), []);
  const cats = useAsync<Category[]>(() => api.categories(), []);
  const feature = soon.data?.items.find((i) => i.status === "active" && i.end_at);
  const categories = (cats.data ?? []).filter((c) => c.active_count > 0);

  return (
    <div className="landing">
      <section className="hero" aria-labelledby="hero-h">
        <div className="hero-copy">
          <h1 id="hero-h">
            Auctions and <span className="nowrap">fixed-price</span> finds, in one place.
          </h1>
          <p className="hero-sub">
            Bid on pieces with a clock running, or buy straight away. Every bid is checked by the server and
            every countdown is the server's, so a close finish is a fair one.
          </p>
          <div className="row">
            <Link className="btn primary" to="/browse">
              Browse the catalogue
            </Link>
            <Link className="btn" to="/assistant">
              Ask the shopping assistant
            </Link>
          </div>
        </div>
        {feature && (
          <Link to={`/p/${feature.id}`} className="hero-lot" aria-label={`Closing soonest: ${feature.title}`}>
            <span className="hero-lot-img">
              <img src={mediaUrl(feature.image)} alt="" />
            </span>
            <span className="hero-lot-body">
              <span className="label">Closing soonest</span>
              <span className="hero-lot-title">{feature.title}</span>
              <span className="hero-lot-row">
                <span>
                  <span className="label">{feature.bid_count > 0 ? "Current bid" : "Starting bid"}</span>
                  <strong>{money((feature.bid_count > 0 ? feature.current_bid : feature.starting_price) ?? feature.display_price)}</strong>
                </span>
                <span className="hero-lot-time">
                  <span className="label">Time left</span>
                  <strong>
                    <Countdown endAt={feature.end_at} />
                  </strong>
                </span>
              </span>
            </span>
          </Link>
        )}
      </section>

      {live.data && live.data.items.length > 0 && (
        <section className="land-section" aria-labelledby="live-h">
          <div className="land-head">
            <h2 id="live-h">Live auctions</h2>
            <Link to="/browse?type=auction">See all auctions</Link>
          </div>
          <div className="grid">
            {live.data.items.slice(0, 4).map((c) => (
              <ProductCardView key={c.id} card={c} />
            ))}
          </div>
        </section>
      )}

      <div className="land-section">
        <ClosingSoon />
      </div>

      {categories.length > 0 && (
        <section className="land-section" aria-labelledby="cat-h">
          <div className="land-head">
            <h2 id="cat-h">Browse by category</h2>
          </div>
          <ul className="cat-index">
            {categories.map((c) => (
              <li key={c.id}>
                <Link to={`/browse?category=${c.id}`}>
                  <span>{c.name}</span>
                  <span className="count">{c.active_count} for sale</span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="land-section" aria-labelledby="how-h">
        <div className="land-head">
          <h2 id="how-h">How bidding works</h2>
        </div>
        <ol className="how">
          {STEPS.map((s, i) => (
            <li key={s.title}>
              <span className="n">{i + 1}</span>
              <h3>{s.title}</h3>
              <p>{s.body}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="land-section" aria-labelledby="trust-h">
        <div className="land-head">
          <h2 id="trust-h">Why you can trust a bid</h2>
        </div>
        <dl className="assure">
          {ASSURANCES.map(([t, d]) => (
            <div key={t}>
              <dt>{t}</dt>
              <dd>{d}</dd>
            </div>
          ))}
        </dl>
      </section>
    </div>
  );
}
