import { Link } from "react-router-dom";
import { useDocumentTitle } from "../lib/hooks";

export function NotFoundPage({ message }: { message?: string }) {
  useDocumentTitle("Not found");
  return (
    <div className="empty">
      <h1>404</h1>
      <p className="muted">{message ?? "We couldn't find that page."}</p>
      <Link className="btn primary" to="/browse">
        Back to the catalogue
      </Link>
    </div>
  );
}
