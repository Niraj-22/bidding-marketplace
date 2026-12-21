import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import { useAsync, useDocumentTitle } from "../lib/hooks";
import { mediaUrl, money } from "../lib/format";
import type { Category, ProductCard, ProductList } from "../lib/types";
import { Countdown, URGENT_MS } from "../components/Countdown";
import { EndingBand } from "../components/EndingBand";
import { ProductCardView, WatchPin } from "../components/ProductCard";

const PROMPTS = [
  "A red leather sofa under 50k",
  "Something for a coffee lover",
  "A gift for a cyclist",
  "Auctions closing tonight",
];

const ASSURANCES: { title: string; body: string; icon: string }[] = [
  {
    title: "The server decides",
    body: "Minimum bids, closing times and stock are enforced inside one database transaction, never in your browser.",
    icon: "M12 3l8 3v6c0 4.5-3.2 8-8 9-4.8-1-8-4.5-8-9V6l8-3zM8.5 12l2.5 2.5L16 9.5",
  },
  {
    title: "One winner per bid",
    body: "If two people send the same amount at the same instant, exactly one is accepted and the other is told to bid again.",
    icon: "M4 7h16M4 12h16M4 17h10",
  },
  {
    title: "Private where it matters",
    body: "A seller's reserve and your auto-bid maximum are never shown, and bidders appear under masked names.",
    icon: "M3 12s3.5-6 9-6 9 6 9 6-3.5 6-9 6-9-6-9-6zM4 4l16 16",
  },
  {
    title: "Stock stays honest",
    body: "Stock drops in the same step as the order, so the last item can only be sold once.",
    icon: "M4 8l8-4 8 4-8 4-8-4zM4 8v8l8 4 8-4V8M12 12v8",
  },
];

/** The editor's pick makes the cover. With none set, the most contested live auction does. */
function pickFeature(items: ProductCard[]): ProductCard | undefined {
  const live = items.filter((i) => i.status === "active" && i.end_at && i.image);
  return live.find((i) => i.featured) ?? [...live].sort((a, b) => b.bid_count - a.bid_count)[0];
}

function Hero({ feature }: { feature: ProductCard | undefined }) {
  const price = feature ? (feature.bid_count > 0 ? feature.current_bid : feature.starting_price) ?? feature.display_price : null;
  const left = feature?.end_at ? new Date(feature.end_at).getTime() - Date.now() : Infinity;
  return (
    <section className="hero" aria-labelledby="hero-h">
      <div className="hero-copy">
        <h1 id="hero-h">
          <span className="line">Rare finds.</span> <span className="line">Bid in real time.</span>
        </h1>
        <p className="hero-sub">Live auctions and fixed-price pieces, closed fairly by the server.</p>
        <div className="hero-actions">
          <Link className="btn primary" to="/browse?type=auction&sort=ending_soon">
            Browse auctions
          </Link>
          <Link className="text-link" to="/assistant">
            Ask the assistant
          </Link>
        </div>
      </div>
      {feature && (
        <div className="hero-lot">
          <Link to={`/p/${feature.id}`} className="hero-photo" aria-label={`${feature.title}, featured auction`}>
            <img src={mediaUrl(feature.image)} alt="" />
          </Link>
          <span className="card-status live">Live auction</span>
          <WatchPin id={feature.id} title={feature.title} />
          <Link to={`/p/${feature.id}`} className="hero-panel">
            <span className="hero-lot-title">{feature.title}</span>
            <span className="hero-figures">
              <span>
                <span className="label">{feature.bid_count > 0 ? "Current bid" : "Starting bid"}</span>
                <strong>{money(price)}</strong>
              </span>
              <span>
                <span className="label">Time left</span>
                <strong className={left <= URGENT_MS ? "urgent" : ""}>
                  <Countdown endAt={feature.end_at} />
                </strong>
              </span>
              <span>
                <span className="label">Bids</span>
                <strong>{feature.bid_count}</strong>
              </span>
            </span>
          </Link>
        </div>
      )}
    </section>
  );
}

export function LandingPage() {
  useDocumentTitle("");
  const nav = useNavigate();
  const [ask, setAsk] = useState("");
  const live = useAsync<ProductList>((s) => api.products({ listing_type: "auction", sort: "newest", limit: 30 }, s), []);
  const recent = useAsync<ProductList>((s) => api.products({ sort: "newest", limit: 24 }, s), []);
  const cats = useAsync<Category[]>(() => api.categories(), []);

  const liveItems = (live.data?.items ?? []).filter((i) => i.status === "active");
  const feature = pickFeature(liveItems);
  // the big tile is the most contested auction; four more follow, newest first
  const rest = liveItems.filter((i) => i.id !== feature?.id);
  const big = [...rest].sort((a, b) => b.bid_count - a.bid_count)[0];
  const grid = big ? [big, ...rest.filter((i) => i.id !== big.id).slice(0, 4)] : [];
  const shown = new Set([feature?.id, ...grid.map((g) => g.id)]);
  const recentItems = (recent.data?.items ?? []).filter((i) => !shown.has(i.id)).slice(0, 8);
  const categories = (cats.data ?? []).filter((c) => c.active_count > 0);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const q = ask.trim();
    nav(q ? `/assistant?q=${encodeURIComponent(q)}` : "/assistant");
  };

  return (
    <div className="landing">
      <Hero feature={feature} />

      {categories.length > 0 && (
        <section className="land-section" aria-labelledby="cat-h">
          <div className="land-head">
            <h2 id="cat-h">Shop by category</h2>
          </div>
          <ul className="cat-row">
            {categories.map((c) => (
              <li key={c.id}>
                <Link to={`/browse?category=${c.id}`} className="cat-tile">
                  <span className="cat-photo">{c.cover && <img src={mediaUrl(c.cover)} alt="" loading="lazy" />}</span>
                  <span className="cat-name">{c.name}</span>
                  <span className="cat-count">{c.active_count} for sale</span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      {grid.length > 0 && (
        <section className="land-section" aria-labelledby="live-h">
          <div className="land-head">
            <h2 id="live-h">Live auctions</h2>
            <Link to="/browse?type=auction">See every auction</Link>
          </div>
          <div className="live-grid">
            {grid.map((c, i) => (
              <ProductCardView key={c.id} card={c} feature={i === 0} />
            ))}
          </div>
        </section>
      )}

      <EndingBand />

      {recentItems.length > 0 && (
        <section className="land-section" aria-labelledby="new-h">
          <div className="land-head">
            <h2 id="new-h">Recently added</h2>
            <Link to="/browse">The full catalogue</Link>
          </div>
          <ul className="recent">
            {recentItems.map((c) => (
              <li key={c.id}>
                <Link to={`/p/${c.id}`} className="recent-item">
                  <span className="recent-photo">
                    <img src={mediaUrl(c.image)} alt="" loading="lazy" />
                  </span>
                  <span className="recent-text">
                    <span className="recent-title">{c.title}</span>
                    <span className="recent-meta">
                      {c.listing_type === "fixed" ? "Fixed price" : "Auction"} in {c.category}
                    </span>
                  </span>
                  <strong className="recent-price">{money(c.display_price)}</strong>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="assist" aria-labelledby="assist-h">
        <div className="assist-inner">
        <div className="assist-copy">
          <h2 id="assist-h">Ask in plain words.</h2>
          <p>The shopping assistant searches what is for sale right now, answers as it thinks, and only ever names real listings.</p>
        </div>
        <div className="assist-box">
          <form onSubmit={submit} className="assist-form">
            <label className="sr-only" htmlFor="assist-q">
              Ask the shopping assistant
            </label>
            <input id="assist-q" value={ask} onChange={(e) => setAsk(e.target.value)} placeholder="Describe what you are looking for" autoComplete="off" />
            <button className="btn live">Ask</button>
          </form>
          <div className="assist-prompts">
            {PROMPTS.map((p) => (
              <Link key={p} to={`/assistant?q=${encodeURIComponent(p)}`}>
                {p}
              </Link>
            ))}
          </div>
        </div>
        </div>
      </section>

      <section className="land-section" aria-labelledby="trust-h">
        <div className="land-head">
          <h2 id="trust-h">Why you can trust a bid</h2>
        </div>
        <ul className="trust">
          {ASSURANCES.map((a) => (
            <li key={a.title}>
              <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d={a.icon} />
              </svg>
              <h3>{a.title}</h3>
              <p>{a.body}</p>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
