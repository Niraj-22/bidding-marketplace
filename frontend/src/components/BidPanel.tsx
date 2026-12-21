import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { api, errorMessage } from "../lib/api";
import { useAuth } from "../lib/AuthContext";
import { useCart } from "../lib/CartContext";
import { dateTime, money } from "../lib/format";
import type { Product } from "../lib/types";
import { Banner } from "./ui";
import { Countdown } from "./Countdown";

interface Props {
  product: Product;
  hasBid: boolean;
  closing: boolean;
  onChanged: () => void;
  /** Lets the page suppress "new bid" toasts for the user's own bids. */
  onOwnBid: () => void;
  onClockEnded: () => void;
}

function LoginPrompt({ text }: { text: string }) {
  const loc = useLocation();
  return (
    <p>
      <Link className="btn primary" to={`/login?next=${encodeURIComponent(loc.pathname)}`}>
        Log in
      </Link>{" "}
      <span className="muted">{text}</span>
    </p>
  );
}

export function BidPanel({ product, hasBid, closing, onChanged, onOwnBid, onClockEnded }: Props) {
  const { user } = useAuth();
  const { refresh: refreshCart } = useCart();
  const nav = useNavigate();

  const minNext = product.min_next_bid ?? product.starting_price ?? 0;
  const inc = product.min_increment ?? 1;
  const [amount, setAmount] = useState<string>(String(minNext));
  const touched = useRef(false);
  const [msg, setMsg] = useState<{ kind: "success" | "error" | "info"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [maxAmount, setMaxAmount] = useState("");
  const [proxyMsg, setProxyMsg] = useState<{ kind: "success" | "error"; text: string } | null>(null);
  const [proxyBusy, setProxyBusy] = useState(false);
  const [buyBusy, setBuyBusy] = useState(false);

  // Keep the prefill following the required minimum until the user types their own value.
  useEffect(() => {
    if (!touched.current) setAmount(String(minNext));
  }, [minNext]);

  const isOwner = Boolean(product.can_edit);
  const phase = product.phase;

  if (phase === "ended") {
    const sold = product.status === "closed_sold";
    return (
      <div className="bid-panel ended">
        {sold ? (
          <p className="ended-line">
            Sold for <strong>{money(product.current_bid ?? product.price)}</strong>
          </p>
        ) : (
          <p className="ended-line">Ended without a sale</p>
        )}
        {product.is_winner && (
          <Banner kind="success" live>
            You won! <Link to="/wins" className="btn primary small">Pay now</Link>
          </Banner>
        )}
      </div>
    );
  }

  if (phase === "scheduled") {
    return (
      <div className="bid-panel">
        <Banner kind="info">
          This auction hasn't started yet. Bidding opens {dateTime(product.start_at)}
          {product.start_at && (
            <>
              {" "}(in <Countdown endAt={product.start_at} onEnd={onClockEnded} />)
            </>
          )}
          .
        </Banner>
      </div>
    );
  }

  const submitBid = async (e: FormEvent) => {
    e.preventDefault();
    const n = Math.floor(Number(amount));
    if (!Number.isFinite(n) || n <= 0) {
      setMsg({ kind: "error", text: "Enter a valid bid amount." });
      return;
    }
    setBusy(true);
    setMsg(null);
    onOwnBid();
    try {
      const r = await api.placeBid(product.id, n);
      touched.current = false;
      setAmount(String(r.min_next_bid));
      setMsg(
        r.leading
          ? { kind: "success", text: `Bid placed. You are leading at ${money(r.current_bid)}.${r.extended ? " The auction was extended by 2 minutes." : ""}` }
          : { kind: "info", text: `Bid placed, but an automatic bid outbid you. Current bid is ${money(r.current_bid)}.` },
      );
      onChanged();
    } catch (err) {
      setMsg({ kind: "error", text: errorMessage(err) });
      onChanged();
    } finally {
      setBusy(false);
    }
  };

  const submitProxy = async (e: FormEvent) => {
    e.preventDefault();
    const n = Math.floor(Number(maxAmount));
    if (!Number.isFinite(n) || n <= 0) {
      setProxyMsg({ kind: "error", text: "Enter a valid maximum amount." });
      return;
    }
    setProxyBusy(true);
    setProxyMsg(null);
    onOwnBid();
    try {
      const r = await api.setProxy(product.id, n);
      setProxyMsg({
        kind: "success",
        text: r.leading
          ? `Maximum set to ${money(n)}. You are leading at ${money(r.current_bid)}.`
          : `Maximum set to ${money(n)}, but another bidder is still ahead at ${money(r.current_bid)}.`,
      });
      setMaxAmount("");
      onChanged();
    } catch (err) {
      setProxyMsg({ kind: "error", text: errorMessage(err) });
    } finally {
      setProxyBusy(false);
    }
  };

  const buyNow = async () => {
    setBuyBusy(true);
    setMsg(null);
    try {
      await api.addToCart(product.id, 1);
      await refreshCart();
      nav("/cart");
    } catch (err) {
      setMsg({ kind: "error", text: errorMessage(err) });
      setBuyBusy(false);
    }
  };

  const quick = [0, 1, 2, 5].map((k) => minNext + k * inc);
  const statusLine = user && !isOwner && (product.is_leading ? "leading" : hasBid || product.my_max_bid ? "outbid" : null);

  return (
    <div className="bid-panel">
      {closing && (
        <Banner kind="info" live>
          Closing…
        </Banner>
      )}
      {statusLine === "leading" && (
        <div className="status-pill leading" role="status">
          ✓ You are leading
        </div>
      )}
      {statusLine === "outbid" && (
        <div className="status-pill outbid" role="status">
          You've been outbid
        </div>
      )}
      {isOwner && <Banner kind="info">This is your listing, so you can't bid on it.</Banner>}

      {!user ? (
        <LoginPrompt text="to place a bid." />
      ) : (
        !isOwner && (
          <>
            <form onSubmit={submitBid} className="bid-form">
              <label htmlFor="bid-amount">Your bid (minimum {money(minNext)})</label>
              <div className="bid-row">
                <div className="money-input">
                  <span aria-hidden="true">₹</span>
                  <input
                    id="bid-amount"
                    inputMode="numeric"
                    type="number"
                    min={minNext}
                    step={1}
                    value={amount}
                    onChange={(e) => {
                      touched.current = true;
                      setAmount(e.target.value);
                    }}
                  />
                </div>
                <button className="btn primary" disabled={busy || closing}>
                  {busy ? "Placing…" : "Place bid"}
                </button>
              </div>
              <div className="quick" role="group" aria-label="Quick amounts">
                {quick.map((q, i) => (
                  <button
                    type="button"
                    key={q}
                    className="btn small"
                    onClick={() => {
                      touched.current = true;
                      setAmount(String(q));
                    }}
                  >
                    {i === 0 ? "Min " : "+"}
                    {i === 0 ? money(q) : money(q - minNext)}
                  </button>
                ))}
              </div>
              <div aria-live="assertive" role="status" className="live-msg">
                {msg && <Banner kind={msg.kind === "error" ? "error" : msg.kind === "info" ? "warn" : "success"}>{msg.text}</Banner>}
              </div>
            </form>

            <details className="proxy" open={Boolean(product.my_max_bid)}>
              <summary>Set a maximum (auto-bid)</summary>
              <p className="muted small">
                Enter the most you're willing to pay. We bid the minimum needed for you and raise your bid
                automatically when others bid, up to your maximum. Your maximum stays private.
              </p>
              {product.my_max_bid ? (
                <p className="small">
                  Your current maximum: <strong>{money(product.my_max_bid)}</strong>
                </p>
              ) : null}
              <form onSubmit={submitProxy} className="bid-row">
                <label className="sr-only" htmlFor="proxy-amount">
                  Maximum bid
                </label>
                <div className="money-input">
                  <span aria-hidden="true">₹</span>
                  <input
                    id="proxy-amount"
                    type="number"
                    inputMode="numeric"
                    min={minNext}
                    placeholder={`e.g. ${money(minNext + 5 * inc).replace("₹", "")}`}
                    value={maxAmount}
                    onChange={(e) => setMaxAmount(e.target.value)}
                  />
                </div>
                <button className="btn" disabled={proxyBusy || closing}>
                  {proxyBusy ? "Saving…" : "Set maximum"}
                </button>
              </form>
              <div aria-live="polite" role="status" className="live-msg">
                {proxyMsg && <Banner kind={proxyMsg.kind}>{proxyMsg.text}</Banner>}
              </div>
            </details>
          </>
        )
      )}

      {product.buy_now_available && product.buy_now_price != null && !isOwner && (
        <div className="buy-now">
          {user ? (
            <button className="btn buy" onClick={buyNow} disabled={buyBusy}>
              {buyBusy ? "Adding…" : `Buy now for ${money(product.buy_now_price)}`}
            </button>
          ) : (
            <LoginPrompt text={`to buy now for ${money(product.buy_now_price)}.`} />
          )}
          <p className="muted small">Skip the bidding and end the auction immediately.</p>
        </div>
      )}
    </div>
  );
}
