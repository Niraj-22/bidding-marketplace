import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { api, errorMessage } from "../lib/api";
import { useAuth } from "../lib/AuthContext";
import { useCart } from "../lib/CartContext";
import { useAsync, useDocumentTitle } from "../lib/hooks";
import { useLiveProduct } from "../lib/live";
import { useToast } from "../lib/ToastContext";
import { money } from "../lib/format";
import type { MyBid, Product } from "../lib/types";
import { BidHistory } from "../components/BidHistory";
import { BidPanel } from "../components/BidPanel";
import { Countdown } from "../components/Countdown";
import { Gallery } from "../components/Gallery";
import { PriceGuidance } from "../components/PriceGuidance";
import { SimilarItems } from "../components/SimilarItems";
import { Banner, ErrorState, PageLoading } from "../components/ui";
import { NotFoundPage } from "./NotFoundPage";

function WatchButton({ productId, initial }: { productId: number; initial: boolean }) {
  const { user } = useAuth();
  const { toast } = useToast();
  const nav = useNavigate();
  const loc = useLocation();
  const [on, setOn] = useState(initial);
  const [busy, setBusy] = useState(false);
  useEffect(() => setOn(initial), [initial, productId]);
  const toggle = async () => {
    if (!user) return nav(`/login?next=${encodeURIComponent(loc.pathname)}`);
    setBusy(true);
    try {
      if (on) await api.unwatch(productId);
      else await api.watch(productId);
      setOn(!on);
      toast(on ? "Removed from your watchlist" : "Added to your watchlist", "success");
    } catch (e) {
      toast(errorMessage(e), "error");
    } finally {
      setBusy(false);
    }
  };
  return (
    <button type="button" className={`watch-btn ${on ? "on" : ""}`} aria-pressed={on} onClick={toggle} disabled={busy}>
      <svg width="16" height="16" viewBox="0 0 24 24" fill={on ? "currentColor" : "none"} stroke="currentColor" strokeWidth="2" aria-hidden="true">
        <path d="M6 3h12a1 1 0 0 1 1 1v17l-7-4-7 4V4a1 1 0 0 1 1-1z" />
      </svg>
      {on ? "Watching" : "Watch"}
    </button>
  );
}

function FixedPurchase({ product }: { product: Product }) {
  const { user } = useAuth();
  const { refresh } = useCart();
  const { toast } = useToast();
  const nav = useNavigate();
  const loc = useLocation();
  const stock = product.stock ?? 0;
  const max = Math.max(1, Math.min(stock, 20));
  const [qty, setQty] = useState(1);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    setQty((q) => Math.min(q, max));
  }, [max]);

  const stockText = stock <= 0 ? "Out of stock" : stock <= 5 ? `Only ${stock} left` : "In stock";
  const stockCls = stock <= 0 ? "stock-out" : stock <= 5 ? "stock-low" : "stock-ok";

  const add = async () => {
    if (!user) {
      nav(`/login?next=${encodeURIComponent(loc.pathname)}`);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.addToCart(product.id, qty);
      await refresh();
      toast(`Added ${qty} × ${product.title} to your cart`, "success");
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="buy-panel">
      <div className="price-block">
        <div className="label">Price</div>
        <div className="big-price">{money(product.price)}</div>
        <div className={stockCls}>{stockText}</div>
      </div>
      {stock > 0 && (
        <div className="row buy-row">
          <div className="stepper" role="group" aria-label="Quantity">
            <button type="button" className="btn small" aria-label="Decrease quantity" disabled={qty <= 1} onClick={() => setQty(qty - 1)}>
              −
            </button>
            <output aria-live="polite">{qty}</output>
            <button type="button" className="btn small" aria-label="Increase quantity" disabled={qty >= max} onClick={() => setQty(qty + 1)}>
              +
            </button>
          </div>
          <button className="btn primary" onClick={add} disabled={busy}>
            {busy ? "Adding…" : "Add to cart"}
          </button>
        </div>
      )}
      <div role="alert">{error && <Banner kind="error">{error}</Banner>}</div>
    </div>
  );
}

function AuctionHeader({
  product,
  flash,
  closing,
  onClockEnded,
}: {
  product: Product;
  flash: boolean;
  closing: boolean;
  onClockEnded: () => void;
}) {
  const bidCount = product.bid_count ?? 0;
  const price = bidCount > 0 ? product.current_bid : product.starting_price;
  const live = product.phase === "live";
  const ended = product.phase === "ended";
  return (
    <div className="price-block auction">
      <div className="label">{ended ? "Final price" : bidCount > 0 ? "Current bid" : "Starting price"}</div>
      <div className={`big-price ${flash ? "flash" : ""}`} aria-live="polite">
        {money(price ?? product.price)}
      </div>
      <div className="auction-meta">
        <span>
          {bidCount} {bidCount === 1 ? "bid" : "bids"}
        </span>
        {product.leader && <span>Leader: {product.leader}</span>}
        {product.has_reserve && (
          <span className={`badge ${product.reserve_met ? "badge-good" : "badge-warn"}`}>
            {product.reserve_met ? "Reserve met" : "Reserve not met"}
          </span>
        )}
      </div>
      {live && (
        <div className="timer-box">
          <span className="label">Time left</span>
          <Countdown endAt={product.end_at} onEnd={onClockEnded} announce className="timer" endedLabel={closing ? "Closing…" : "Ended"} />
          <p className="timer-note">A bid in the last 2 minutes extends the auction by 2 minutes.</p>
        </div>
      )}
    </div>
  );
}

export function ProductPage() {
  const { id } = useParams();
  const { user } = useAuth();
  const { toast } = useToast();
  const ownBidAt = useRef(0);
  const { product, bids, error, loading, live, closing, refresh, markClockEnded } = useLiveProduct(id, {
    onNewBids: (nb) => {
      if (Date.now() - ownBidAt.current < 4000) return;
      const top = nb.reduce((a, b) => (b.amount > a.amount ? b : a), nb[0]);
      toast(`New bid: ${money(top.amount)}`, "info");
    },
  });
  useDocumentTitle(product?.title ?? "");

  const isAuction = product ? product.listing_type !== "fixed" : false;
  const bidCount = product?.bid_count ?? 0;

  // Does this user have a bid here? (needed to tell "outbid" from "no bid yet")
  const myBids = useAsync<MyBid[]>(() => (user && isAuction ? api.myBids() : Promise.resolve([])), [user?.id, isAuction, bidCount]);
  const hasBid = Boolean(myBids.data?.some((b) => String(b.product_id) === id));

  const [flash, setFlash] = useState(false);
  const prevBid = useRef<number | null | undefined>(undefined);
  useEffect(() => {
    const cur = product?.current_bid;
    if (prevBid.current !== undefined && cur !== prevBid.current) {
      setFlash(true);
      const t = window.setTimeout(() => setFlash(false), 1100);
      prevBid.current = cur;
      return () => window.clearTimeout(t);
    }
    prevBid.current = cur;
  }, [product?.current_bid]);
  useEffect(() => {
    prevBid.current = undefined;
  }, [id]);

  if (loading && !product) return <PageLoading label="Loading item…" />;
  if (error && !product) {
    if (error.status === 404) return <NotFoundPage message="That item doesn't exist or was removed." />;
    return <ErrorState message={error.message} onRetry={() => void refresh()} />;
  }
  if (!product) return null;

  return (
    <div className="product-page">
      <nav className="crumbs" aria-label="Breadcrumb">
        <Link to="/browse">Browse</Link>
        {product.category && (
          <>
            {" / "}
            <Link to={product.category_id ? `/browse?category=${product.category_id}` : "/browse"}>{product.category}</Link>
          </>
        )}
      </nav>

      <div className="lot">
        <Gallery images={product.images} title={product.title} />
        <div className="lot-side">
          <div className="title-row">
            <h1>{product.title}</h1>
            {isAuction && (
              <span className={`live-dot ${live}`} title={live === "live" ? "Live updates connected" : "Updating by polling"}>
                <span className="dot" aria-hidden="true" />
                {live === "live" ? "Live" : live === "polling" ? "Polling" : "Connecting"}
              </span>
            )}
          </div>
          <div className="lot-cat">
            {product.category}
            {product.seller && !product.seller.is_you && (
              <span className="seller">
                Sold by <strong>{product.seller.name}</strong>
                <span className="muted"> ({product.seller.live_listings} for sale, {product.seller.completed_sales} sold)</span>
              </span>
            )}
          </div>
          {!product.seller?.is_you && <WatchButton productId={product.id} initial={Boolean(product.watching)} />}

          {isAuction ? (
            <div className="paddle">
              <AuctionHeader product={product} flash={flash} closing={closing} onClockEnded={markClockEnded} />
              <BidPanel
                product={product}
                hasBid={hasBid}
                closing={closing}
                onChanged={() => void refresh()}
                onOwnBid={() => (ownBidAt.current = Date.now())}
                onClockEnded={() => void refresh()}
              />
            </div>
          ) : (
            <FixedPurchase product={product} />
          )}
        </div>
      </div>

      <div className="lot-below">
        <div>
          <section className="section">
            <h2>Description</h2>
            <p className="prewrap">{product.description || "No description provided."}</p>
            {product.tags.length > 0 && (
              <div className="chips" aria-label="Tags">
                {product.tags.map((t) => (
                  <Link key={t} className="chip" to={`/browse?q=${encodeURIComponent(t)}`}>
                    {t}
                  </Link>
                ))}
              </div>
            )}
          </section>
          {Object.keys(product.specs).length > 0 && (
            <section className="section">
              <h2>Specifications</h2>
              <dl className="specs">
                {Object.entries(product.specs).map(([k, v]) => (
                  <div key={k}>
                    <dt>{k}</dt>
                    <dd>{v}</dd>
                  </div>
                ))}
              </dl>
            </section>
          )}
          {isAuction && <PriceGuidance key={product.id} productId={product.id} bidCount={bidCount} />}
        </div>
        {isAuction && (
          <div>
            <BidHistory bids={bids} />
          </div>
        )}
      </div>

      <SimilarItems key={product.id} productId={product.id} />
    </div>
  );
}
