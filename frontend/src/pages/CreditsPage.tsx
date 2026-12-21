import { useEffect, useState } from "react";
import { useDocumentTitle } from "../lib/hooks";

interface Credit {
  file: string;
  title: string;
  author: string;
  license: string;
  page: string;
}

/** Every photograph on the site is an openly licensed Wikimedia Commons file; this page credits each one. */
export function CreditsPage() {
  useDocumentTitle("Photo credits");
  const [credits, setCredits] = useState<Credit[] | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    fetch("/photos/credits.json")
      .then((r) => (r.ok ? (r.json() as Promise<Credit[]>) : Promise.reject(new Error("missing"))))
      .then(setCredits)
      .catch(() => setFailed(true));
  }, []);
  return (
    <div className="credits">
      <div className="page-head">
        <div>
          <h1>Photo credits</h1>
          <p>The pictures in this demo are real photographs from Wikimedia Commons, used under their open licences. The listings themselves are demonstration data.</p>
        </div>
      </div>
      {failed && <p className="muted">The credits list could not be loaded.</p>}
      {credits && (
        <ul className="credit-list">
          {credits.map((c) => (
            <li key={c.file}>
              <a href={c.page} target="_blank" rel="noopener noreferrer">
                {c.title}
              </a>
              <span className="muted">
                {c.author}, {c.license}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
