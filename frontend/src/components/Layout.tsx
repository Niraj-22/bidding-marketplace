import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../lib/AuthContext";
import { useCart } from "../lib/CartContext";

function SearchShortcut() {
  const nav = useNavigate();
  const loc = useLocation();
  const [value, setValue] = useState("");

  useEffect(() => {
    if (loc.pathname === "/") setValue(new URLSearchParams(loc.search).get("q") ?? "");
  }, [loc.pathname, loc.search]);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const q = value.trim();
    nav(q ? `/?q=${encodeURIComponent(q)}` : "/");
  };
  return (
    <form className="header-search" role="search" onSubmit={submit}>
      <label className="sr-only" htmlFor="hdr-search">
        Search the catalogue
      </label>
      <input
        id="hdr-search"
        type="search"
        placeholder="Search items…"
        value={value}
        onChange={(e) => setValue(e.target.value)}
      />
    </form>
  );
}

function UserMenu() {
  const { user, logout } = useAuth();
  const nav = useNavigate();
  const loc = useLocation();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setOpen(false);
  }, [loc.pathname]);
  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  if (!user) {
    return (
      <div className="auth-links">
        <Link className="btn small" to="/login">
          Log in
        </Link>
        <Link className="btn small primary" to="/signup">
          Sign up
        </Link>
      </div>
    );
  }
  return (
    <div className="user-menu" ref={ref}>
      <button
        className="btn small user-btn"
        aria-expanded={open}
        aria-haspopup="true"
        onClick={() => setOpen((o) => !o)}
      >
        <span className="user-name">{user.name}</span>
        <span className={`badge badge-${user.role === "admin" ? "info" : "muted"}`}>{user.role}</span>
        <span aria-hidden="true">▾</span>
      </button>
      {open && (
        <div className="menu" role="menu">
          <div className="menu-head muted small">{user.email}</div>
          <Link role="menuitem" to="/orders">
            My orders
          </Link>
          <Link role="menuitem" to="/wins">
            My wins
          </Link>
          <Link role="menuitem" to="/bids">
            My bids
          </Link>
          {user.role === "admin" && (
            <Link role="menuitem" to="/admin">
              Seller dashboard
            </Link>
          )}
          <button
            role="menuitem"
            onClick={async () => {
              await logout();
              nav("/");
            }}
          >
            Log out
          </button>
        </div>
      )}
    </div>
  );
}

export function Layout() {
  const { count } = useCart();
  const { user } = useAuth();
  const loc = useLocation();
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [loc.pathname]);

  return (
    <div className="shell">
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <header className="site-header">
        <div className="container header-row">
          <Link to="/" className="logo">
            <svg width="26" height="26" viewBox="0 0 32 32" aria-hidden="true">
              <rect width="32" height="32" rx="7" fill="currentColor" />
              <path d="M9 22l5-12 3 7 2-4 4 9z" fill="#fff" />
            </svg>
            <span>Marketplace</span>
          </Link>
          <SearchShortcut />
          <nav className="header-nav" aria-label="Main">
            <NavLink to="/" end className="nav-link">
              Browse
            </NavLink>
            {user?.role === "admin" && (
              <NavLink to="/admin" className="nav-link">
                Sell
              </NavLink>
            )}
            <Link to="/cart" className="cart-link" aria-label={`Cart, ${count} ${count === 1 ? "item" : "items"}`}>
              <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
                <circle cx="9" cy="20" r="1.5" />
                <circle cx="18" cy="20" r="1.5" />
                <path d="M2 3h3l2.7 11.4a2 2 0 0 0 2 1.6h7.7a2 2 0 0 0 2-1.5L21 7H6" />
              </svg>
              {count > 0 && <span className="cart-badge">{count}</span>}
            </Link>
            <UserMenu />
          </nav>
        </div>
      </header>
      <main id="main" className="container main">
        <Outlet />
      </main>
      <footer className="site-footer">
        <div className="container">
          <span>Marketplace demo · fixed-price items and live auctions</span>
          <span className="muted">Payments are mocked. No real money moves.</span>
        </div>
      </footer>
    </div>
  );
}
