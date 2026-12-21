import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../lib/AuthContext";
import { useCart } from "../lib/CartContext";
import { useUnread } from "../lib/useUnread";

function SearchShortcut() {
  const nav = useNavigate();
  const loc = useLocation();
  const [value, setValue] = useState("");

  useEffect(() => {
    if (loc.pathname === "/browse") setValue(new URLSearchParams(loc.search).get("q") ?? "");
  }, [loc.pathname, loc.search]);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const q = value.trim();
    nav(q ? `/browse?q=${encodeURIComponent(q)}` : "/browse");
  };
  return (
    <form className="header-search" role="search" onSubmit={submit}>
      <label className="sr-only" htmlFor="hdr-search">
        Search the catalogue
      </label>
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
        <circle cx="11" cy="11" r="7" />
        <path d="M20 20l-3.5-3.5" />
      </svg>
      <input
        id="hdr-search"
        type="search"
        placeholder="Search the catalogue"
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
        <Link className="text-link" to="/login">
          Log in
        </Link>
        <Link className="btn small primary" to="/signup">
          Create account
        </Link>
      </div>
    );
  }
  return (
    <div className="user-menu" ref={ref}>
      <button
        className="avatar-btn"
        aria-expanded={open}
        aria-haspopup="true"
        aria-label={`Account menu for ${user.name}`}
        onClick={() => setOpen((o) => !o)}
      >
        <span className="avatar" aria-hidden="true">
          {user.name.trim().charAt(0).toUpperCase()}
        </span>
        <span className="user-name">{user.name.split(" ")[0]}</span>
        <span className="caret" aria-hidden="true">
          ▾
        </span>
      </button>
      {open && (
        <div className="menu" role="menu">
          <div className="menu-head">
            <strong>{user.name}</strong>
            <span className="muted small">
              {user.email} · {user.role === "admin" ? "Seller" : "Buyer"}
            </span>
          </div>
          <Link role="menuitem" to="/bids">
            My bids
          </Link>
          <Link role="menuitem" to="/watchlist">
            Watchlist
          </Link>
          <Link role="menuitem" to="/wins">
            Wins
          </Link>
          <Link role="menuitem" to="/orders">
            Orders
          </Link>
          {user.role === "admin" && (
            <Link role="menuitem" to="/admin">
              My listings
            </Link>
          )}
          <Link role="menuitem" to="/profile">
            Profile
          </Link>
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
  const { unread } = useUnread();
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
          <Link to="/" className="logo" aria-label="NC Marketplace, home">
            NC Marketplace
          </Link>
          <nav className="header-links" aria-label="Main">
            <NavLink to="/browse">Browse</NavLink>
            <NavLink to="/assistant">Assistant</NavLink>
            <NavLink to="/watchlist">Watchlist</NavLink>
            {user?.role === "admin" && <NavLink to="/admin">Sell</NavLink>}
          </nav>
          <SearchShortcut />
          <div className="header-actions">
            {user && (
              <Link to="/notifications" className="icon-link" aria-label={`Notifications${unread ? `, ${unread} unread` : ""}`}>
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
                  <path d="M6 9a6 6 0 1 1 12 0c0 6 2.5 7.5 2.5 7.5h-17S6 15 6 9z" />
                  <path d="M10 20a2 2 0 0 0 4 0" />
                </svg>
                {unread > 0 && <span className="cart-badge">{unread > 9 ? "9+" : unread}</span>}
              </Link>
            )}
            <Link to="/cart" className="icon-link" aria-label={`Cart, ${count} ${count === 1 ? "item" : "items"}`}>
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
                <circle cx="9" cy="20" r="1.5" />
                <circle cx="18" cy="20" r="1.5" />
                <path d="M2 3h3l2.7 11.4a2 2 0 0 0 2 1.6h7.7a2 2 0 0 0 2-1.5L21 7H6" />
              </svg>
              {count > 0 && <span className="cart-badge">{count}</span>}
            </Link>
            <UserMenu />
          </div>
        </div>
      </header>
      <main id="main" className={loc.pathname === "/" ? "main-bleed" : "container main"}>
        <Outlet />
      </main>
      <footer className="site-footer">
        <div className="container">
          <div className="footer-grid">
            <div className="footer-brand">
              <Link to="/" className="logo">
                NC Marketplace
              </Link>
              <p>Live auctions and fixed-price pieces. Every bid is checked, and every clock is kept, by the server.</p>
            </div>
            <nav className="footer-col" aria-label="Browse">
              <h2>Browse</h2>
              <Link to="/browse">All listings</Link>
              <Link to="/browse?type=auction&sort=ending_soon">Closing soon</Link>
              <Link to="/browse?type=fixed">Buy now</Link>
              <Link to="/assistant">Shopping assistant</Link>
            </nav>
            <nav className="footer-col" aria-label="Account">
              <h2>Account</h2>
              <Link to="/bids">My bids</Link>
              <Link to="/watchlist">Watchlist</Link>
              <Link to="/orders">Orders</Link>
              {user?.role === "admin" ? <Link to="/admin/new">Create a listing</Link> : <Link to="/signup">Create an account</Link>}
            </nav>
          </div>
          <div className="footer-base">
            <span>Payments are mocked in this demo. No real money moves.</span>
            <span>
              Built by{" "}
              <a href="https://niraj-chordia.vercel.app/" target="_blank" rel="noopener noreferrer">
                Niraj Chordia
              </a>
            </span>
            <span className="photo-credits">
              Photographs from Wikimedia Commons, credited on the <Link to="/credits">credits page</Link>.
            </span>
          </div>
        </div>
      </footer>
    </div>
  );
}
