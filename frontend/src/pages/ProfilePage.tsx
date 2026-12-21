import { useState, type FormEvent } from "react";
import { api, errorMessage } from "../lib/api";
import { useAuth } from "../lib/AuthContext";
import { useDocumentTitle } from "../lib/hooks";
import { useToast } from "../lib/ToastContext";
import { AccountShell } from "../components/AccountShell";
import { Banner } from "../components/ui";

export function ProfilePage() {
  useDocumentTitle("Profile");
  const { user, setUser } = useAuth();
  const { toast } = useToast();
  const [name, setName] = useState(user?.name ?? "");
  const [nameBusy, setNameBusy] = useState(false);
  const [nameErr, setNameErr] = useState<string | null>(null);
  const [cur, setCur] = useState("");
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const [pwBusy, setPwBusy] = useState(false);
  const [pwErr, setPwErr] = useState<string | null>(null);

  const saveName = async (e: FormEvent) => {
    e.preventDefault();
    setNameErr(null);
    setNameBusy(true);
    try {
      setUser(await api.updateProfile(name.trim()));
      toast("Name updated", "success");
    } catch (err) {
      setNameErr(errorMessage(err));
    } finally {
      setNameBusy(false);
    }
  };

  const savePassword = async (e: FormEvent) => {
    e.preventDefault();
    setPwErr(null);
    if (next.length < 8) return setPwErr("Use at least 8 characters for the new password.");
    if (next !== again) return setPwErr("The new passwords do not match.");
    setPwBusy(true);
    try {
      await api.changePassword(cur, next);
      setCur("");
      setNext("");
      setAgain("");
      toast("Password changed", "success");
    } catch (err) {
      setPwErr(errorMessage(err));
    } finally {
      setPwBusy(false);
    }
  };

  return (
    <AccountShell title="Profile" subtitle="Your name and password.">
      <div className="settings">
        <form className="settings-block" onSubmit={saveName}>
          <h2>Your details</h2>
          <div className="field">
            <label htmlFor="p-email">Email</label>
            <input id="p-email" value={user?.email ?? ""} disabled />
            <span className="hint">Your email is your login and cannot be changed here.</span>
          </div>
          <div className="field">
            <label htmlFor="p-name">Name</label>
            <input id="p-name" value={name} minLength={2} maxLength={60} required onChange={(e) => setName(e.target.value)} />
            <span className="hint">Other bidders only see a masked version, such as {name.trim() ? `${name.trim()[0]}***${name.trim().split(" ")[0].slice(-1)}` : "R***t"}.</span>
          </div>
          <div role="alert">{nameErr && <Banner kind="error">{nameErr}</Banner>}</div>
          <button className="btn primary" disabled={nameBusy || name.trim().length < 2 || name.trim() === user?.name}>
            {nameBusy ? "Saving…" : "Save name"}
          </button>
        </form>

        <form className="settings-block" onSubmit={savePassword}>
          <h2>Change password</h2>
          <div className="field">
            <label htmlFor="pw-cur">Current password</label>
            <input id="pw-cur" type="password" autoComplete="current-password" value={cur} onChange={(e) => setCur(e.target.value)} required />
          </div>
          <div className="field">
            <label htmlFor="pw-new">New password</label>
            <input id="pw-new" type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} required />
            <span className="hint">At least 8 characters.</span>
          </div>
          <div className="field">
            <label htmlFor="pw-again">Repeat the new password</label>
            <input id="pw-again" type="password" autoComplete="new-password" value={again} onChange={(e) => setAgain(e.target.value)} required />
          </div>
          <div role="alert">{pwErr && <Banner kind="error">{pwErr}</Banner>}</div>
          <button className="btn primary" disabled={pwBusy || !cur || !next || !again}>
            {pwBusy ? "Changing…" : "Change password"}
          </button>
        </form>
      </div>
    </AccountShell>
  );
}
