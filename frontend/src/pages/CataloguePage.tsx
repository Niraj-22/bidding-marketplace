import { useEffect, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../lib/api";
import { useAsync, useDocumentTitle } from "../lib/hooks";
import { money } from "../lib/format";
import type { AiSearchResult, Category, Interpreted, ProductList } from "../lib/types";
import { CardSkeletons, ClosingSoon, ProductCardView } from "../components/ProductCard";
import { Banner, EmptyState, ErrorState } from "../components/ui";

const LIMIT = 12;
const SORTS: [string, string][] = [
  ["newest", "Newest"],
  ["price_asc", "Price: low to high"],
  ["price_desc", "Price: high to low"],
  ["ending_soon", "Ending soon"],
];
const TYPES: [string, string][] = [
  ["", "All"],
  ["fixed", "Buy now"],
  ["auction", "Auction"],
];

function interpretedChips(i: Interpreted, categories: Category[]): string[] {
  const chips: string[] = [];
  const kw = Array.isArray(i.keywords) ? i.keywords.join(" ") : i.keywords;
  if (kw) chips.push(`Keywords: ${kw}`);
  if (i.category !== null && i.category !== undefined && i.category !== "") {
    const byId = categories.find((c) => String(c.id) === String(i.category));
    chips.push(`Category: ${byId ? byId.name : String(i.category)}`);
  }
  if (i.min_price !== null && i.min_price !== undefined && i.max_price !== null && i.max_price !== undefined) {
    chips.push(`Price: ${money(i.min_price)} – ${money(i.max_price)}`);
  } else if (i.max_price !== null && i.max_price !== undefined) {
    chips.push(`Under ${money(i.max_price)}`);
  } else if (i.min_price !== null && i.min_price !== undefined) {
    chips.push(`Over ${money(i.min_price)}`);
  }
  if (i.listing_type) {
    chips.push(`Type: ${i.listing_type === "fixed" ? "Buy now" : i.listing_type === "auction" ? "Auction" : i.listing_type}`);
  }
  return chips;
}

export function CataloguePage() {
  useDocumentTitle("Browse");
  const [params, setParams] = useSearchParams();
  const q = params.get("q") ?? "";
  const category = params.get("category") ?? "";
  const type = params.get("type") ?? "";
  const sort = params.get("sort") ?? "newest";
  const page = Math.max(1, Number(params.get("page")) || 1);
  const ai = params.get("ai") === "1";

  const [text, setText] = useState(q);
  useEffect(() => {
    setText(q);
  }, [q]);

  const cats = useAsync<Category[]>(() => api.categories(), []);
  const categories = cats.data ?? [];

  const update = (patch: Record<string, string | null>, resetPage = true) => {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(patch)) {
      if (v === null || v === "") next.delete(k);
      else next.set(k, v);
    }
    if (resetPage && !("page" in patch)) next.delete("page");
    setParams(next);
  };

  const useAi = ai && q.trim() !== "";
  const list = useAsync<ProductList | AiSearchResult>(
    (signal) =>
      useAi
        ? api.aiSearch(q.trim(), signal)
        : api.products(
            {
              q: q.trim() || undefined,
              category: category || undefined,
              listing_type: type || undefined,
              sort: sort !== "newest" ? sort : undefined,
              page,
              limit: LIMIT,
            },
            signal,
          ),
    [useAi, q, category, type, sort, page],
  );

  const submit = (e: FormEvent) => {
    e.preventDefault();
    update({ q: text.trim() });
  };

  const data = list.data;
  const aiResult = useAi && data && "mode" in data ? data : null;
  const total = data?.total ?? 0;
  const pages = aiResult ? 1 : Math.max(1, Math.ceil(total / LIMIT));
  const filtersActive = Boolean(q || category || type || (sort !== "newest"));

  const [railOpen, setRailOpen] = useState(false);
  const activeCount = [category, type, sort !== "newest" ? sort : ""].filter(Boolean).length;
  const showClosing = !ai && !q && !category && !type && sort === "newest" && page === 1;

  return (
    <div>
      <header className="browse-head">
        <h1>Browse</h1>
        <form className="search-bar" role="search" onSubmit={submit}>
          <div className="search-input">
            <label className="sr-only" htmlFor="q">
              Search products
            </label>
            <input
              id="q"
              type="search"
              value={text}
              placeholder={ai ? "Try: red leather sofa under 50k" : "Search by keyword"}
              onChange={(e) => setText(e.target.value)}
            />
            <button className="btn primary" type="submit">
              Search
            </button>
          </div>
          <label className={`ai-toggle ${ai ? "on" : ""}`}>
            <input
              type="checkbox"
              checked={ai}
              onChange={(e) => update({ ai: e.target.checked ? "1" : null, q: text.trim() })}
            />
            <span className="switch" aria-hidden="true" />
            <span>Describe it in plain words</span>
          </label>
        </form>
        {ai && q.trim() === "" && (
          <p className="muted small">Mention a material, colour or budget. We read your sentence into filters and match by meaning.</p>
        )}
      </header>

      <div className={`browse ${ai ? "solo" : ""}`}>
        {!ai && (
          <aside className="rail" aria-label="Filters">
            <button
              type="button"
              className="btn rail-toggle"
              aria-expanded={railOpen}
              aria-controls="rail-body"
              onClick={() => setRailOpen((o) => !o)}
            >
              {railOpen ? "Hide filters" : `Filters${activeCount ? ` (${activeCount})` : ""}`}
            </button>
            <div id="rail-body" className={`rail-body ${railOpen ? "open" : ""}`}>
              <div>
                <h2>Category</h2>
                <ul className="cat-list">
                  <li>
                    <button type="button" className={category === "" ? "active" : ""} onClick={() => update({ category: "" })}>
                      <span>All categories</span>
                    </button>
                  </li>
                  {categories.map((c) => (
                    <li key={c.id}>
                      <button
                        type="button"
                        className={category === String(c.id) ? "active" : ""}
                        aria-pressed={category === String(c.id)}
                        onClick={() => update({ category: String(c.id) })}
                      >
                        <span>{c.name}</span>
                        <span className="count">{c.active_count}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
              <div>
                <h2 id="f-type-l">Sale type</h2>
                <div className="segmented" role="group" aria-labelledby="f-type-l">
                  {TYPES.map(([v, label]) => (
                    <button
                      key={v}
                      type="button"
                      className={type === v ? "active" : ""}
                      aria-pressed={type === v}
                      onClick={() => update({ type: v })}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </div>
              <div className="field">
                <label htmlFor="f-sort">
                  <h2 style={{ margin: 0 }}>Sort by</h2>
                </label>
                <select id="f-sort" value={sort} onChange={(e) => update({ sort: e.target.value === "newest" ? null : e.target.value })}>
                  {SORTS.map(([v, label]) => (
                    <option key={v} value={v}>
                      {label}
                    </option>
                  ))}
                </select>
              </div>
              {filtersActive && (
                <button className="btn link-btn" type="button" onClick={() => { setText(""); setParams(new URLSearchParams()); }}>
                  Clear all filters
                </button>
              )}
            </div>
          </aside>
        )}

        <section aria-label="Results">
          {showClosing && <ClosingSoon />}

          {aiResult && (
            <div className="ai-panel" aria-live="polite">
              <div className="chips">
                <span className={`badge ${aiResult.mode === "semantic" ? "badge-ai" : "badge-warn"}`}>
                  {aiResult.mode === "semantic" && <i className="spark" aria-hidden="true" />}
                  {aiResult.mode === "semantic" ? "Matched by meaning" : "Keyword fallback"}
                </span>
                {interpretedChips(aiResult.interpreted, categories).map((c) => (
                  <span className="chip" key={c}>
                    {c}
                  </span>
                ))}
              </div>
              {aiResult.notice && <Banner kind="warn">{aiResult.notice}</Banner>}
            </div>
          )}

          <div className="result-meta" aria-live="polite">
            {!list.loading && !list.error && data && (
              <span>
                <strong>{total}</strong> {total === 1 ? "result" : "results"}
                {q && <> for “{q}”</>}
              </span>
            )}
          </div>

          {list.loading && <CardSkeletons n={8} />}
          {!list.loading && list.error && <ErrorState message={list.error} onRetry={list.reload} />}
          {!list.loading && !list.error && data && data.items.length === 0 && (
            <EmptyState title="Nothing matches yet">
              Try fewer or different words{ai ? "" : ", or clear the filters"}.
            </EmptyState>
          )}
          {!list.loading && !list.error && data && data.items.length > 0 && (
            <div className="grid">
              {data.items.map((c) => (
                <ProductCardView key={c.id} card={c} />
              ))}
            </div>
          )}

          {!list.loading && !list.error && pages > 1 && (
            <nav className="pager" aria-label="Pagination">
              <button className="btn" disabled={page <= 1} onClick={() => update({ page: String(page - 1) }, false)}>
                Previous
              </button>
              <span className="muted">
                Page {page} of {pages}
              </span>
              <button className="btn" disabled={page >= pages} onClick={() => update({ page: String(page + 1) }, false)}>
                Next
              </button>
            </nav>
          )}
        </section>
      </div>
    </div>
  );
}
