import { useState, type FormEvent } from "react";
import { Banner } from "./ui";

interface Props {
  idPrefix: string;
  submitLabel: string;
  busyLabel: string;
  onSubmit: (cardNumber: string) => Promise<void>;
  disabled?: boolean;
  onCancel?: () => void;
}

/** Mock card form shared by checkout and "Pay now". */
export function CardForm({ idPrefix, submitLabel, busyLabel, onSubmit, disabled, onCancel }: Props) {
  const [card, setCard] = useState("4242 4242 4242 4242");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await onSubmit(card);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Payment failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="card-form">
      <div role="alert">{error && <Banner kind="error">{error}</Banner>}</div>
      <div className="field">
        <label htmlFor={`${idPrefix}-card`}>Card number</label>
        <input
          id={`${idPrefix}-card`}
          inputMode="numeric"
          autoComplete="cc-number"
          value={card}
          onChange={(e) => setCard(e.target.value)}
          required
          aria-describedby={`${idPrefix}-hint`}
        />
        <span id={`${idPrefix}-hint`} className="hint">
          Mock payment: any number works except one ending 0002, which is declined.
        </span>
      </div>
      <div className="row">
        <button className="btn primary" disabled={busy || disabled}>
          {busy ? busyLabel : submitLabel}
        </button>
        {onCancel && (
          <button type="button" className="btn" onClick={onCancel} disabled={busy}>
            Cancel
          </button>
        )}
      </div>
    </form>
  );
}
