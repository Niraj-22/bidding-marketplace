import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, isAbort } from "../lib/api";
import { money } from "../lib/format";
import type { Comparable, Guidance, PriceStats } from "../lib/types";

const VERDICT: Record<string, { label: string; cls: string; hint: string }> = {
  low: { label: "Low", cls: "verdict-low", hint: "Priced below comparable items" },
  fair: { label: "Fair", cls: "verdict-fair", hint: "In line with comparable items" },
  high: { label: "High", cls: "verdict-high", hint: "Priced above comparable items" },
};
const SCALE = ["low", "fair", "high"] as const;

export function ComparableList({ items }: { items: Comparable[] }) {
  if (!items.length) return null;
  return (
    <div>
      <h4>Comparable items</h4>
      <ul className="comparables">
        {items.map((c) => (
          <li key={c.id}>
            <Link to={`/p/${c.id}`}>{c.title}</Link>
            <span>
              {money(c.price)} <span className="muted small">{c.kind.replace(/_/g, " ")}</span>
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function StatsLine({ stats }: { stats: PriceStats | null }) {
  if (!stats || !stats.n || stats.median === null) return null;
  return (
    <p className="stats-line small">
      Based on {stats.n} comparable {stats.n === 1 ? "item" : "items"}. Median {money(stats.median)}
      {stats.p25 !== null && stats.p75 !== null && <>, typical range {money(stats.p25)} to {money(stats.p75)}</>}.
    </p>
  );
}

export function SourceNote({ source }: { source: string }) {
  if (source === "statistics")
    return <p className="muted small">Computed from comparable sales (AI explanation unavailable).</p>;
  if (source === "ai") return <p className="muted small">AI assessment, grounded in the comparable sales above.</p>;
  return null;
}

export function PriceGuidance({ productId, bidCount }: { productId: number; bidCount: number }) {
  const [data, setData] = useState<Guidance | null>(null);
  const [failed, setFailed] = useState(false);
  const [loading, setLoading] = useState(true);
  const first = useRef(true);

  useEffect(() => {
    const ctrl = new AbortController();
    // First load immediately; later bid-count changes are debounced.
    const delay = first.current ? 0 : 1500;
    first.current = false;
    const t = window.setTimeout(() => {
      api
        .guidance(productId, ctrl.signal)
        .then((g) => {
          setData(g);
          setFailed(false);
          setLoading(false);
        })
        .catch((e: unknown) => {
          if (isAbort(e)) return;
          setFailed(true);
          setLoading(false);
        });
    }, delay);
    return () => {
      window.clearTimeout(t);
      ctrl.abort();
    };
  }, [productId, bidCount]);

  const v = data?.verdict ? VERDICT[data.verdict] : null;

  return (
    <section className="section guidance" aria-labelledby="guidance-h">
      <h2 id="guidance-h">Is this price fair?</h2>
      {loading && !data && (
        <div aria-hidden="true">
          <div className="skeleton line short" />
          <div className="skeleton line" />
          <div className="skeleton line" />
        </div>
      )}
      {!loading && failed && !data && <p className="muted">Guidance unavailable.</p>}
      {data && (
        <div className="guidance-body" aria-live="polite">
          {data.source === "none" || !v ? (
            <p className="muted">Not enough comparable data to judge this price yet.</p>
          ) : (
            <>
              <div className="scale" role="img" aria-label={`Price verdict: ${v.label}`}>
                {SCALE.map((k) => (
                  <span key={k} className={data.verdict === k ? "on" : ""}>
                    {VERDICT[k].label}
                  </span>
                ))}
              </div>
              <p className="verdict-hint">{v.hint}</p>
            </>
          )}
          {data.reasoning.length > 0 && (
            <ul className="reasons">
              {data.reasoning.map((r, i) => (
                <li key={i}>{r}</li>
              ))}
            </ul>
          )}
          {data.suggested_max_bid !== null && data.source !== "none" && (
            <p className="small">
              Suggested maximum bid: <strong>{money(data.suggested_max_bid)}</strong>
            </p>
          )}
          <StatsLine stats={data.stats} />
          <ComparableList items={data.comparables} />
          <SourceNote source={data.source} />
        </div>
      )}
    </section>
  );
}
