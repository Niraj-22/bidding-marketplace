import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { streamChat, type ChatTurn } from "../lib/chat";
import { useDocumentTitle } from "../lib/hooks";
import type { ChatDone, ProductCard } from "../lib/types";
import { ProductCardView } from "../components/ProductCard";

interface Message {
  role: "user" | "assistant";
  text: string;
  done?: ChatDone;
  error?: string;
  streaming?: boolean;
}

const SUGGESTIONS = [
  "A red leather sofa under 50k",
  "Something for a coffee lover",
  "Which auctions are closing soon and still cheap?",
  "A gift for someone who likes cycling",
];

/** Turn [#12] markers into links, but only for items the server verified were really retrieved. */
function renderAnswer(text: string, done: ChatDone | undefined) {
  const known = new Map<number, ProductCard>((done?.products ?? []).map((p) => [p.id, p]));
  return text.replace(/\*\*/g, "").split(/([\[\u3010(]\s*#\s*\d+\s*[\]\u3011)])/g).map((part, i) => {
    const m = /^[\[\u3010(]\s*#\s*(\d+)\s*[\]\u3011)]$/.exec(part);
    if (!m) return <span key={i}>{part}</span>;
    const id = Number(m[1]);
    if (!done) return <span key={i} className="muted">{part}</span>; // still streaming: not verified yet
    const item = known.get(id);
    return item ? (
      <Link key={i} to={`/p/${id}`} className="cite">
        {item.title}
      </Link>
    ) : null; // an id the server did not retrieve is dropped, never shown as real
  });
}

export function AssistantPage() {
  useDocumentTitle("Shopping assistant");
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const ctrl = useRef<AbortController | null>(null);
  const [params] = useSearchParams();
  const asked = useRef(false);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end", behavior: "smooth" });
  }, [messages]);
  useEffect(() => () => ctrl.current?.abort(), []);

  const send = async (raw: string) => {
    const question = raw.trim();
    if (!question || busy) return;
    const history: ChatTurn[] = [
      ...messages.filter((m) => !m.error && m.text).map((m) => ({ role: m.role, content: m.text })),
      { role: "user", content: question },
    ];
    setMessages((m) => [...m, { role: "user", text: question }, { role: "assistant", text: "", streaming: true }]);
    setInput("");
    setBusy(true);
    ctrl.current = new AbortController();
    const patchLast = (f: (m: Message) => Message) =>
      setMessages((all) => all.map((m, i) => (i === all.length - 1 ? f(m) : m)));
    try {
      const done = await streamChat(history, (t) => patchLast((m) => ({ ...m, text: m.text + t })), ctrl.current.signal);
      patchLast((m) => ({ ...m, done, streaming: false }));
    } catch (e) {
      if (e instanceof DOMException && e.name === "AbortError") {
        patchLast((m) => ({ ...m, streaming: false }));
      } else {
        patchLast((m) => ({ ...m, streaming: false, error: e instanceof Error ? e.message : "Something went wrong." }));
      }
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    const q = params.get("q");
    if (q && !asked.current) {
      asked.current = true;
      void send(q);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    void send(input);
  };

  return (
    <div className="assistant">
      <div className="page-head">
        <div>
          <h1>Shopping assistant</h1>
          <p>Ask in plain words. Answers use only what is for sale right now, and every item it names is a real listing.</p>
        </div>
      </div>

      <div className="chat" aria-live="polite" aria-busy={busy}>
        {messages.length === 0 && (
          <div className="chat-empty">
            <p className="muted">Try one of these, or describe what you are looking for.</p>
            <div className="chips">
              {SUGGESTIONS.map((s) => (
                <button key={s} type="button" className="chip chip-btn" onClick={() => void send(s)}>
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}
        {messages.map((m, i) =>
          m.role === "user" ? (
            <div className="msg user" key={i}>
              <p>{m.text}</p>
            </div>
          ) : (
            <div className="msg assistant" key={i}>
              {m.error ? (
                <p className="danger-text">{m.error}</p>
              ) : (
                <p className={m.streaming ? "streaming" : ""}>
                  {m.text ? renderAnswer(m.text, m.done) : <span className="muted">Looking through the catalogue…</span>}
                </p>
              )}
              {m.done && m.done.products.length > 0 && (
                <div className="chat-products">
                  <div className="label">
                    {m.done.source === "fallback" ? "Closest matches" : m.done.cited.length ? "Mentioned above" : "Related items"}
                  </div>
                  <div className="row-scroll">
                    {(m.done.cited.length ? m.done.products.filter((p) => m.done!.cited.includes(p.id)) : m.done.products.slice(0, 4)).map((p) => (
                      <ProductCardView key={p.id} card={p} />
                    ))}
                  </div>
                </div>
              )}
              {m.done?.source === "fallback" && (
                <p className="muted small">The AI model was unavailable, so these came from search alone.</p>
              )}
            </div>
          ),
        )}
        <div ref={endRef} />
      </div>

      <form className="chat-input" onSubmit={submit}>
        <label className="sr-only" htmlFor="chat-q">
          Ask the assistant
        </label>
        <input id="chat-q" value={input} maxLength={1000} onChange={(e) => setInput(e.target.value)} placeholder="What are you looking for?" autoComplete="off" />
        {busy ? (
          <button type="button" className="btn" onClick={() => ctrl.current?.abort()}>
            Stop
          </button>
        ) : (
          <button className="btn primary" disabled={!input.trim()}>
            Ask
          </button>
        )}
      </form>
    </div>
  );
}
