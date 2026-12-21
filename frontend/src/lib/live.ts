import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError, errorMessage, isAbort } from "./api";
import { serverNow, syncServerTime } from "./clock";
import { useAuth } from "./AuthContext";
import type { Bid, BidUpdateEvent, Product } from "./types";

export type LiveState = "connecting" | "live" | "polling";

interface Options {
  /** Called for bids that arrive through the stream (not the initial load). */
  onNewBids?: (bids: Bid[]) => void;
}

const bidKey = (b: Bid) => `${b.amount}|${b.at}|${b.bidder}`;

export function useLiveProduct(id: string | undefined, opts: Options = {}) {
  const { user } = useAuth();
  const userId = user?.id ?? null;
  const [product, setProduct] = useState<Product | null>(null);
  const [bids, setBids] = useState<Bid[]>([]);
  const [error, setError] = useState<{ status: number; message: string } | null>(null);
  const [loading, setLoading] = useState(true);
  const [live, setLive] = useState<LiveState>("connecting");
  const [closing, setClosing] = useState(false);
  const onNewBidsRef = useRef(opts.onNewBids);
  onNewBidsRef.current = opts.onNewBids;

  const inflight = useRef(false);
  const queued = useRef(false);
  const alive = useRef(true);

  const fetchProduct = useCallback(async (): Promise<Product | null> => {
    if (!id) return null;
    // Coalesce overlapping refreshes: at most one running plus one queued.
    if (inflight.current) {
      queued.current = true;
      return null;
    }
    inflight.current = true;
    try {
      const p = await api.product(id);
      if (!alive.current) return null;
      syncServerTime(p.server_time);
      setProduct(p);
      setError(null);
      return p;
    } catch (e) {
      if (!isAbort(e) && alive.current) {
        // Keep showing the last good data on transient errors.
        setProduct((cur) => {
          if (!cur) setError({ status: e instanceof ApiError ? e.status : 0, message: errorMessage(e) });
          return cur;
        });
      }
      return null;
    } finally {
      inflight.current = false;
      if (queued.current && alive.current) {
        queued.current = false;
        void fetchProduct();
      }
    }
  }, [id]);

  const fetchBids = useCallback(async () => {
    if (!id) return;
    try {
      const b = await api.bids(id);
      if (alive.current) setBids(b);
    } catch {
      /* history is secondary */
    }
  }, [id]);

  const refresh = useCallback(async () => {
    await Promise.all([fetchProduct(), fetchBids()]);
  }, [fetchProduct, fetchBids]);

  // Initial load (and reload when the logged-in user changes: is_leading etc. are per-user).
  useEffect(() => {
    alive.current = true;
    setLoading(true);
    setProduct(null);
    setBids([]);
    setError(null);
    setClosing(false);
    void refresh().finally(() => alive.current && setLoading(false));
    return () => {
      alive.current = false;
    };
  }, [refresh, userId]);

  // SSE with polling fallback.
  useEffect(() => {
    if (!id) return;
    let es: EventSource | null = null;
    let pollTimer: number | null = null;
    let reopenTimer: number | null = null;
    let stopped = false;

    const startPolling = () => {
      if (pollTimer !== null) return;
      pollTimer = window.setInterval(() => void refresh(), 2000);
    };
    const stopPolling = () => {
      if (pollTimer !== null) {
        window.clearInterval(pollTimer);
        pollTimer = null;
      }
    };

    const onUpdate = (ev: MessageEvent<string>) => {
      let data: BidUpdateEvent;
      try {
        data = JSON.parse(ev.data) as BidUpdateEvent;
      } catch {
        return;
      }
      setProduct((cur) => {
        if (!cur) return cur;
        const next: Product = {
          ...cur,
          current_bid: data.current_bid ?? cur.current_bid,
          bid_count: data.bid_count ?? cur.bid_count,
          end_at: data.end_at ?? cur.end_at,
          status: data.status ?? cur.status,
        };
        if (data.status && data.status !== "active") next.phase = "ended";
        return next;
      });
      if (data.new_bids?.length) {
        const incoming = data.new_bids;
        setBids((cur) => {
          const seen = new Set(cur.map(bidKey));
          const fresh = incoming.filter((b) => !seen.has(bidKey(b)));
          return [...fresh.sort((a, b) => b.amount - a.amount), ...cur];
        });
        onNewBidsRef.current?.(incoming);
      }
      void fetchProduct();
      if (!data.new_bids?.length || data.status !== "active") void fetchBids();
    };

    const open = () => {
      if (stopped) return;
      es = new EventSource(`/api/products/${id}/events`, { withCredentials: true });
      es.addEventListener("update", onUpdate as EventListener);
      es.onopen = () => {
        setLive("live");
        stopPolling();
        void refresh(); // catch anything missed while disconnected
      };
      es.onerror = () => {
        setLive("polling");
        startPolling();
        // A CLOSED stream will not retry by itself.
        if (es && es.readyState === EventSource.CLOSED && reopenTimer === null) {
          es.close();
          reopenTimer = window.setTimeout(() => {
            reopenTimer = null;
            open();
          }, 3000);
        }
      };
    };
    setLive("connecting");
    open();

    return () => {
      stopped = true;
      es?.close();
      stopPolling();
      if (reopenTimer !== null) window.clearTimeout(reopenTimer);
    };
  }, [id, refresh, fetchProduct, fetchBids]);

  // After the clock hits zero the server closes the auction; poll until it reports "ended".
  const markClockEnded = useCallback(() => {
    setClosing(true);
    void refresh();
  }, [refresh]);

  useEffect(() => {
    if (!closing) return;
    const endMs = product?.end_at ? new Date(product.end_at).getTime() : 0;
    if (product && (product.phase !== "live" || endMs > serverNow())) {
      setClosing(false); // closed, or a late bid extended the auction
      return;
    }
    const t = window.setInterval(() => void refresh(), 1500);
    return () => window.clearInterval(t);
  }, [closing, product, refresh]);

  return { product, bids, error, loading, live, closing, refresh, markClockEnded };
}
