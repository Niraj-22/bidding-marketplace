import type { ReactNode } from "react";
import { NavLink } from "react-router-dom";
import { useAuth } from "../lib/AuthContext";

/** One frame for everything that is "mine": bids, wins, orders and (for sellers) listings. */
export function AccountShell({
  title,
  subtitle,
  actions,
  children,
}: {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
  children: ReactNode;
}) {
  const { user } = useAuth();
  return (
    <div className="account">
      <nav className="account-nav" aria-label="Your account">
        <NavLink to="/bids">My bids</NavLink>
        <NavLink to="/watchlist">Watchlist</NavLink>
        <NavLink to="/wins">Wins</NavLink>
        <NavLink to="/orders">Orders</NavLink>
        <NavLink to="/notifications">Notifications</NavLink>
        {user?.role === "admin" && <NavLink to="/admin">My listings</NavLink>}
        <NavLink to="/profile">Profile</NavLink>
      </nav>
      <div className="account-main">
        <div className="page-head">
          <div>
            <h1>{title}</h1>
            {subtitle && <p>{subtitle}</p>}
          </div>
          {actions}
        </div>
        {children}
      </div>
    </div>
  );
}
