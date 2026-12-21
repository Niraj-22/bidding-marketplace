import type { ReactNode } from "react";
import { Link, Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../lib/AuthContext";

export function Banner({
  kind = "info",
  children,
  live = false,
}: {
  kind?: "info" | "error" | "success" | "warn";
  children: ReactNode;
  live?: boolean;
}) {
  return (
    <div className={`banner banner-${kind}`} role={kind === "error" ? "alert" : live ? "status" : undefined}>
      {children}
    </div>
  );
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="empty">
      <h3>{title}</h3>
      {children && <div className="muted">{children}</div>}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="empty" role="alert">
      <h3>Something went wrong</h3>
      <p className="muted">{message}</p>
      {onRetry && (
        <button className="btn" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  );
}

export function PageLoading({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="page-loading" role="status">
      <span className="spinner" aria-hidden="true" /> {label}
    </div>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const map: Record<string, string> = {
    leading: "good",
    won: "good",
    paid: "good",
    active: "info",
    live: "info",
    outbid: "bad",
    lost: "muted",
    pending_payment: "warn",
    closed_sold: "muted",
    closed_unsold: "muted",
  };
  const label: Record<string, string> = {
    pending_payment: "Payment pending",
    closed_sold: "Sold",
    closed_unsold: "Unsold",
  };
  const text = label[status] ?? status.charAt(0).toUpperCase() + status.slice(1);
  return <span className={`badge badge-${map[status] ?? "muted"}`}>{text}</span>;
}

/** Wrap protected pages: redirect to /login with a return path. */
export function RequireAuth({ children, role }: { children: ReactNode; role?: "admin" }) {
  const { user, loading } = useAuth();
  const loc = useLocation();
  if (loading) return <PageLoading />;
  if (!user) {
    const next = encodeURIComponent(loc.pathname + loc.search);
    return <Navigate to={`/login?next=${next}`} replace />;
  }
  if (role && user.role !== role) {
    return (
      <div className="empty">
        <h2>403 — Not allowed</h2>
        <p className="muted">This area is for seller accounts only.</p>
        <Link className="btn" to="/browse">
          Back to the catalogue
        </Link>
      </div>
    );
  }
  return <>{children}</>;
}
