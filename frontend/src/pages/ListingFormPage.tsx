import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, errorMessage } from "../lib/api";
import { useAsync, useDocumentTitle } from "../lib/hooks";
import { isoToLocalInput, localInputToIso, money } from "../lib/format";
import { useToast } from "../lib/ToastContext";
import type { Category, ListingType, PricingSuggestion, Product, ProductInput } from "../lib/types";
import { ComparableList, SourceNote, StatsLine } from "../components/PriceGuidance";
import { Banner, ErrorState, PageLoading } from "../components/ui";

interface SpecRow {
  k: string;
  v: string;
}

interface FormState {
  title: string;
  description: string;
  categoryId: string;
  specs: SpecRow[];
  tags: string;
  images: string;
  type: ListingType;
  price: string;
  stock: string;
  startingPrice: string;
  reserve: string;
  minIncrement: string;
  startAt: string;
  endAt: string;
  buyNow: string;
}

const pad = (n: number) => String(n).padStart(2, "0");
function localNow(offsetHours = 0): string {
  const d = new Date(Date.now() + offsetHours * 3600_000);
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

const blank = (): FormState => ({
  title: "",
  description: "",
  categoryId: "",
  specs: [{ k: "", v: "" }],
  tags: "",
  images: "",
  type: "fixed",
  price: "",
  stock: "1",
  startingPrice: "",
  reserve: "",
  minIncrement: "100",
  startAt: localNow(0),
  endAt: localNow(24),
  buyNow: "",
});

function fromProduct(p: Product): FormState {
  const specs = Object.entries(p.specs).map(([k, v]) => ({ k, v }));
  return {
    title: p.title,
    description: p.description,
    categoryId: p.category_id ? String(p.category_id) : "",
    specs: specs.length ? specs : [{ k: "", v: "" }],
    tags: p.tags.join(", "),
    images: p.images.join("\n"),
    type: p.listing_type,
    price: p.price != null ? String(p.price) : "",
    stock: p.stock != null ? String(p.stock) : "1",
    startingPrice: p.starting_price != null ? String(p.starting_price) : "",
    reserve: p.reserve_price != null ? String(p.reserve_price) : "",
    minIncrement: p.min_increment != null ? String(p.min_increment) : "100",
    startAt: isoToLocalInput(p.start_at),
    endAt: isoToLocalInput(p.end_at),
    buyNow: p.buy_now_price != null ? String(p.buy_now_price) : "",
  };
}

const num = (s: string): number | undefined => {
  const t = s.trim();
  if (!t) return undefined;
  const n = Number(t);
  return Number.isFinite(n) ? Math.round(n) : undefined;
};

export function ListingFormPage() {
  const { id } = useParams();
  const editing = Boolean(id);
  useDocumentTitle(editing ? "Edit listing" : "Create a listing");
  const nav = useNavigate();
  const { toast } = useToast();

  const cats = useAsync<Category[]>(() => api.categories(), []);
  const existing = useAsync<Product | null>(() => (id ? api.product(id) : Promise.resolve(null)), [id]);

  const [form, setForm] = useState<FormState>(blank);
  const [initial, setInitial] = useState<Product | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [ai, setAi] = useState<PricingSuggestion | null>(null);
  const [aiBusy, setAiBusy] = useState(false);
  const [aiError, setAiError] = useState<string | null>(null);
  const [step, setStep] = useState(0);
  const [notes, setNotes] = useState("");
  const [draftBusy, setDraftBusy] = useState(false);
  const [draftMsg, setDraftMsg] = useState<{ kind: "success" | "warn" | "error"; text: string } | null>(null);

  useEffect(() => {
    if (existing.data) {
      setForm(fromProduct(existing.data));
      setInitial(existing.data);
    }
  }, [existing.data]);

  const set = <K extends keyof FormState>(k: K, v: FormState[K]) => setForm((f) => ({ ...f, [k]: v }));
  const isAuction = form.type !== "fixed";
  const locked = Boolean(initial && initial.listing_type !== "fixed" && (initial.bid_count ?? 0) > 0);

  const suggest = async () => {
    setAiBusy(true);
    setAiError(null);
    setAi(null);
    try {
      setAi(
        await api.pricingHelper({
          title: form.title.trim(),
          description: form.description.trim(),
          category_id: form.categoryId ? Number(form.categoryId) : null,
        }),
      );
    } catch (e) {
      setAiError(errorMessage(e));
    } finally {
      setAiBusy(false);
    }
  };

  const useSuggestion = () => {
    if (!ai) return;
    setForm((f) => ({
      ...f,
      startingPrice: ai.suggested_start != null ? String(ai.suggested_start) : f.startingPrice,
      reserve: ai.suggested_reserve != null ? String(ai.suggested_reserve) : f.reserve,
    }));
  };

  // Unchanged datetime fields keep their exact original value (the input drops seconds).
  const isoFor = (value: string, original: string | null | undefined): string | undefined => {
    if (!value) return undefined;
    if (original && isoToLocalInput(original) === value) return original;
    return localInputToIso(value);
  };

  /** Turn the seller's rough notes into a draft listing. The seller reviews and edits everything. */
  const draftFromNotes = async () => {
    setDraftBusy(true);
    setDraftMsg(null);
    try {
      const d = await api.listingDraft(notes.trim());
      setForm((f) => ({
        ...f,
        title: d.title || f.title,
        description: d.description || f.description,
        categoryId: d.category_id ? String(d.category_id) : f.categoryId,
        tags: d.tags.length ? d.tags.join(", ") : f.tags,
        specs: Object.keys(d.specs).length ? Object.entries(d.specs).map(([k, v]) => ({ k, v })) : f.specs,
      }));
      setDraftMsg(
        d.source === "ai"
          ? { kind: "success", text: "Draft added below. It only rewords your notes, so check every detail before you continue." }
          : { kind: "warn", text: "The AI was unavailable, so this is a simple draft made from your own words. Edit it below." },
      );
    } catch (e) {
      setDraftMsg({ kind: "error", text: errorMessage(e) });
    } finally {
      setDraftBusy(false);
    }
  };

  /** Check one step before moving on. Returns the problem to show, or null. */
  const problemIn = (n: number): string | null => {
    if (n === 0) {
      if (form.title.trim().length < 3) return "Give the item a title of at least 3 characters.";
      if (!form.categoryId) return "Choose a category.";
    }
    if (n === 1) {
      if (form.type === "fixed") {
        if (!num(form.price) || (num(form.price) ?? 0) < 1) return "Enter a price.";
      } else {
        if (!num(form.startingPrice) || (num(form.startingPrice) ?? 0) < 1) return "Enter a starting price.";
        if (!num(form.minIncrement) || (num(form.minIncrement) ?? 0) < 1) return "Enter a minimum bid increment.";
        if (form.type === "auction_buy_now" && !num(form.buyNow)) return "Enter a Buy-Now price.";
        if (!form.startAt || !form.endAt) return "Set both a start and an end time.";
      }
    }
    return null;
  };
  const goTo = (n: number) => {
    // moving forward means every earlier step must be valid; moving back is always allowed
    for (let i = 0; i < n; i++) {
      const p = problemIn(i);
      if (p) {
        setError(p);
        setStep(i);
        return;
      }
    }
    setError(null);
    setStep(n);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (step < 2) {
      goTo(step + 1); // Enter inside a field advances the step instead of publishing early
      return;
    }
    setError(null);
    if (!form.categoryId) {
      setError("Choose a category.");
      return;
    }
    const specs: Record<string, string> = {};
    for (const r of form.specs) if (r.k.trim()) specs[r.k.trim()] = r.v.trim();
    const body: ProductInput = {
      title: form.title.trim(),
      description: form.description.trim(),
      category_id: Number(form.categoryId),
      specs,
      tags: form.tags.split(",").map((t) => t.trim()).filter(Boolean),
      images: form.images.split("\n").map((t) => t.trim()).filter(Boolean),
      listing_type: form.type,
    };
    if (form.type === "fixed") {
      body.price = num(form.price);
      body.stock = num(form.stock) ?? 0;
    } else {
      body.starting_price = num(form.startingPrice);
      body.reserve_price = num(form.reserve) ?? null;
      body.min_increment = num(form.minIncrement);
      if (!form.startAt || !form.endAt) {
        setError("Set both a start and an end time.");
        return;
      }
      body.start_at = isoFor(form.startAt, initial?.start_at);
      body.end_at = isoFor(form.endAt, initial?.end_at);
      if (form.type === "auction_buy_now") body.buy_now_price = num(form.buyNow) ?? null;
    }
    setBusy(true);
    try {
      const saved = editing && id ? await api.updateProduct(Number(id), body) : await api.createProduct(body);
      toast(editing ? "Listing updated" : "Listing created", "success");
      nav(`/p/${saved.id}`);
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  };

  if (editing && existing.loading) return <PageLoading />;
  if (editing && existing.error) return <ErrorState message={existing.error} onRetry={existing.reload} />;
  if (editing && existing.data && !existing.data.can_edit) {
    return (
      <div className="empty">
        <h2>You can't edit this listing</h2>
        <p className="muted">Only the seller who created it can change it.</p>
        <Link className="btn" to="/admin">
          Back to your listings
        </Link>
      </div>
    );
  }

  return (
    <form className="listing-form" onSubmit={submit} noValidate>
      <div className="page-head">
        <div>
          <h1>{editing ? "Edit listing" : "Create a listing"}</h1>
          <p>{editing ? "Change what buyers see. Pricing locks once bidding starts." : "Three short steps. Nothing is public until you publish."}</p>
        </div>
        <Link to="/admin" className="btn">
          Cancel
        </Link>
      </div>
      <ol className="steps" aria-label="Progress">
        {["Item", "Pricing", "Review"].map((label, i) => (
          <li key={label} className={i === step ? "current" : i < step ? "done" : ""}>
            <button type="button" aria-current={i === step ? "step" : undefined} onClick={() => goTo(i)}>
              <span className="n">{i + 1}</span>
              {label}
            </button>
          </li>
        ))}
      </ol>
      <div role="alert">{error && <Banner kind="error">{error}</Banner>}</div>
      {locked && (
        <Banner kind="warn">
          This auction already has bids, so its type, pricing and start time are locked. You can still edit the
          description, images and end time.
        </Banner>
      )}

      <div hidden={step !== 0}>
      <fieldset className="panel">
        <legend>About the item</legend>
        <div className="ai-helper">
          <label htmlFor="notes">
            <strong>Start from rough notes</strong> <span className="muted">(optional)</span>
          </label>
          <textarea
            id="notes"
            rows={3}
            maxLength={1500}
            value={notes}
            placeholder={"What it is, how old, what condition, anything you know.\nFor example: old teak side table, two drawers, a few scratches on top"}
            onChange={(e) => setNotes(e.target.value)}
          />
          <div className="row">
            <button type="button" className="btn" onClick={draftFromNotes} disabled={draftBusy || notes.trim().length < 10}>
              {draftBusy ? "Writing a draft…" : "Draft the listing"}
            </button>
            <span className="hint">Fills the title, description, category and tags. It never adds details you did not write.</span>
          </div>
          <div aria-live="polite">{draftMsg && <Banner kind={draftMsg.kind}>{draftMsg.text}</Banner>}</div>
        </div>
        <div className="field">
          <label htmlFor="title">Title</label>
          <input id="title" required minLength={3} maxLength={200} value={form.title} onChange={(e) => set("title", e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="desc">Description</label>
          <textarea id="desc" rows={5} maxLength={5000} value={form.description} onChange={(e) => set("description", e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="cat">Category</label>
          <select id="cat" required value={form.categoryId} onChange={(e) => set("categoryId", e.target.value)}>
            <option value="">Select a category…</option>
            {(cats.data ?? []).map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="tags">Tags</label>
          <input id="tags" value={form.tags} placeholder="vintage, leather, sofa" onChange={(e) => set("tags", e.target.value)} aria-describedby="tags-h" />
          <span id="tags-h" className="hint">Comma separated, up to 12.</span>
        </div>
        <div className="field">
          <label htmlFor="imgs">Image URLs (optional)</label>
          <textarea id="imgs" rows={3} value={form.images} placeholder={"https://…/photo1.jpg\nhttps://…/photo2.jpg"} onChange={(e) => set("images", e.target.value)} aria-describedby="imgs-h" />
          <span id="imgs-h" className="hint">One per line, up to 8. Leave empty and we add a placeholder.</span>
        </div>
      </fieldset>

      <fieldset className="panel">
        <legend>Specifications</legend>
        {form.specs.map((r, i) => (
          <div className="spec-row" key={i}>
            <label className="sr-only" htmlFor={`sk-${i}`}>
              Specification name {i + 1}
            </label>
            <input id={`sk-${i}`} placeholder="Name (e.g. Material)" value={r.k} onChange={(e) => set("specs", form.specs.map((x, j) => (j === i ? { ...x, k: e.target.value } : x)))} />
            <label className="sr-only" htmlFor={`sv-${i}`}>
              Specification value {i + 1}
            </label>
            <input id={`sv-${i}`} placeholder="Value (e.g. Leather)" value={r.v} onChange={(e) => set("specs", form.specs.map((x, j) => (j === i ? { ...x, v: e.target.value } : x)))} />
            <button type="button" className="btn small" aria-label={`Remove specification ${i + 1}`} onClick={() => set("specs", form.specs.length > 1 ? form.specs.filter((_, j) => j !== i) : [{ k: "", v: "" }])}>
              ✕
            </button>
          </div>
        ))}
        <button type="button" className="btn small" onClick={() => set("specs", [...form.specs, { k: "", v: "" }])}>
          Add specification
        </button>
      </fieldset>
      </div>

      <div hidden={step !== 1}>

      <fieldset className="panel" disabled={locked}>
        <legend>How it sells</legend>
        <div className="radio-group" role="radiogroup" aria-label="Listing type">
          {(
            [
              ["fixed", "Fixed price"],
              ["auction", "Auction"],
              ["auction_buy_now", "Auction with Buy-Now"],
            ] as const
          ).map(([v, label]) => (
            <label key={v} className={`radio ${form.type === v ? "on" : ""}`}>
              <input type="radio" name="ltype" value={v} checked={form.type === v} onChange={() => set("type", v)} />
              {label}
            </label>
          ))}
        </div>

        {form.type === "fixed" ? (
          <div className="grid-2">
            <div className="field">
              <label htmlFor="price">Price (₹)</label>
              <input id="price" type="number" min={1} required value={form.price} onChange={(e) => set("price", e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="stock">Stock</label>
              <input id="stock" type="number" min={0} required value={form.stock} onChange={(e) => set("stock", e.target.value)} />
            </div>
          </div>
        ) : (
          <>
            <div className="ai-helper">
              <button type="button" className="btn" onClick={suggest} disabled={aiBusy || locked || form.title.trim().length < 3 || !form.categoryId}>
                {aiBusy ? "Checking comparable sales…" : "Suggest a starting price"}
              </button>
              <span className="hint">
                {form.title.trim().length < 3 || !form.categoryId ? "Add a title and category first." : "Uses comparable past sales."}
              </span>
              <div aria-live="polite">
                {aiError && <Banner kind="warn">Pricing suggestion unavailable right now ({aiError}). You can still set prices yourself.</Banner>}
                {ai && (
                  <div className="ai-result">
                    {ai.source === "none" || (ai.suggested_start == null && ai.suggested_reserve == null) ? (
                      <p className="muted">Not enough comparable data to suggest a price.</p>
                    ) : (
                      <>
                        <p>
                          Suggested start <strong>{money(ai.suggested_start)}</strong>
                          {ai.suggested_reserve != null && (
                            <>
                              {", "}reserve <strong>{money(ai.suggested_reserve)}</strong>
                            </>
                          )}
                        </p>
                        {ai.reasoning.length > 0 && (
                          <ul className="reasons">
                            {ai.reasoning.map((r, i) => (
                              <li key={i}>{r}</li>
                            ))}
                          </ul>
                        )}
                        <StatsLine stats={ai.stats} />
                        <ComparableList items={ai.comparables} />
                        <SourceNote source={ai.source} />
                        <button type="button" className="btn primary small" onClick={useSuggestion}>
                          Use these values
                        </button>
                      </>
                    )}
                  </div>
                )}
              </div>
            </div>

            <div className="grid-2">
              <div className="field">
                <label htmlFor="sp">Starting price (₹)</label>
                <input id="sp" type="number" min={1} required value={form.startingPrice} onChange={(e) => set("startingPrice", e.target.value)} />
              </div>
              <div className="field">
                <label htmlFor="rs">Reserve price (₹, optional)</label>
                <input id="rs" type="number" min={1} value={form.reserve} onChange={(e) => set("reserve", e.target.value)} aria-describedby="rs-h" />
                <span id="rs-h" className="hint">Hidden minimum: below this the item doesn't sell.</span>
              </div>
              <div className="field">
                <label htmlFor="mi">Minimum bid increment (₹)</label>
                <input id="mi" type="number" min={1} required value={form.minIncrement} onChange={(e) => set("minIncrement", e.target.value)} />
              </div>
              {form.type === "auction_buy_now" && (
                <div className="field">
                  <label htmlFor="bn">Buy-Now price (₹)</label>
                  <input id="bn" type="number" min={1} required value={form.buyNow} onChange={(e) => set("buyNow", e.target.value)} />
                </div>
              )}
              <div className="field">
                <label htmlFor="sa">Start time</label>
                <input id="sa" type="datetime-local" required value={form.startAt} onChange={(e) => set("startAt", e.target.value)} />
              </div>
            </div>
          </>
        )}
      </fieldset>

      {isAuction && (
        <fieldset className="panel">
          <legend>Schedule</legend>
          <div className="field">
            <label htmlFor="ea">End time</label>
            <input id="ea" type="datetime-local" required value={form.endAt} onChange={(e) => set("endAt", e.target.value)} aria-describedby="ea-h" />
            <span id="ea-h" className="hint">Local time. Late bids extend the auction by 2 minutes.</span>
          </div>
        </fieldset>
      )}

      </div>

      <div hidden={step !== 2} className="review">
        <fieldset className="panel">
          <legend>Review and publish</legend>
          <dl>
            <div><dt>Title</dt><dd>{form.title || "—"}</dd></div>
            <div><dt>Category</dt><dd>{(cats.data ?? []).find((c) => String(c.id) === form.categoryId)?.name ?? "—"}</dd></div>
            <div><dt>Sale type</dt><dd>{form.type === "fixed" ? "Fixed price" : form.type === "auction" ? "Auction" : "Auction with Buy-Now"}</dd></div>
            {form.type === "fixed" ? (
              <>
                <div><dt>Price</dt><dd>{money(num(form.price))}</dd></div>
                <div><dt>In stock</dt><dd>{form.stock || "0"}</dd></div>
              </>
            ) : (
              <>
                <div><dt>Starting price</dt><dd>{money(num(form.startingPrice))}</dd></div>
                <div><dt>Minimum increment</dt><dd>{money(num(form.minIncrement))}</dd></div>
                {num(form.reserve) ? <div><dt>Reserve (hidden)</dt><dd>{money(num(form.reserve))}</dd></div> : null}
                {form.type === "auction_buy_now" && <div><dt>Buy-Now price</dt><dd>{money(num(form.buyNow))}</dd></div>}
                <div><dt>Starts</dt><dd>{form.startAt ? new Date(form.startAt).toLocaleString() : "—"}</dd></div>
                <div><dt>Ends</dt><dd>{form.endAt ? new Date(form.endAt).toLocaleString() : "—"}</dd></div>
              </>
            )}
            <div><dt>Pictures</dt><dd>{form.images.trim() ? `${form.images.split("\n").filter((l) => l.trim()).length} added` : "A placeholder will be used"}</dd></div>
          </dl>
        </fieldset>
      </div>

      <div className="row form-actions">
        {step > 0 ? (
          <button type="button" className="btn" onClick={() => goTo(step - 1)}>
            Back
          </button>
        ) : (
          <Link to="/admin" className="btn">
            Cancel
          </Link>
        )}
        {step < 2 ? (
          <button type="button" className="btn primary" onClick={() => goTo(step + 1)}>
            Continue
          </button>
        ) : (
          <button className="btn live" disabled={busy}>
            {busy ? "Publishing…" : editing ? "Save changes" : "Publish listing"}
          </button>
        )}
      </div>
    </form>
  );
}
