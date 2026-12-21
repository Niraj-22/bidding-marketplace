import { syncFromDateHeader } from "./clock";
import type {
  AdminListing,
  AiSearchResult,
  Bid,
  BidResult,
  Cart,
  Category,
  Guidance,
  ListingDraft,
  MyBid,
  NotificationList,
  Order,
  PricingSuggestion,
  Product,
  ProductCard,
  ProductInput,
  ProductList,
  User,
} from "./types";

export class ApiError extends Error {
  status: number;
  code: string;
  extra: Record<string, unknown>;
  constructor(status: number, code: string, message: string, extra: Record<string, unknown> = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.extra = extra;
  }
}

interface RequestOptions {
  method?: string;
  body?: unknown;
  signal?: AbortSignal;
}

export async function request<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      method: opts.method ?? "GET",
      credentials: "include",
      headers: opts.body !== undefined ? { "Content-Type": "application/json" } : undefined,
      body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
      signal: opts.signal,
    });
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw e;
    throw new ApiError(0, "network", "Cannot reach the server. Check your connection and try again.");
  }
  syncFromDateHeader(res.headers.get("Date"));
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }
  if (!res.ok) {
    const err = (data as { error?: { code?: string; message?: string } } | null)?.error;
    const detail = (data as { detail?: unknown } | null)?.detail;
    const message =
      err?.message ?? (typeof detail === "string" ? detail : `Request failed (${res.status})`);
    throw new ApiError(res.status, err?.code ?? "error", message, (err ?? {}) as Record<string, unknown>);
  }
  return data as T;
}

export function errorMessage(e: unknown): string {
  return e instanceof Error ? e.message : "Something went wrong";
}

export function isAbort(e: unknown): boolean {
  return e instanceof DOMException && e.name === "AbortError";
}

const q = (params: Record<string, string | number | undefined | null>): string => {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "") sp.set(k, String(v));
  }
  const s = sp.toString();
  return s ? `?${s}` : "";
};

export const api = {
  // auth
  me: () => request<User>("/auth/me"),
  login: (email: string, password: string) =>
    request<User>("/auth/login", { method: "POST", body: { email, password } }),
  signup: (email: string, name: string, password: string) =>
    request<User>("/auth/signup", { method: "POST", body: { email, name, password } }),
  logout: () => request<void>("/auth/logout", { method: "POST" }),

  updateProfile: (name: string) => request<User>("/auth/me", { method: "PATCH", body: { name } }),
  changePassword: (current_password: string, new_password: string) =>
    request<void>("/auth/password", { method: "POST", body: { current_password, new_password } }),

  // notifications and watchlist
  notifications: () => request<NotificationList>("/notifications"),
  unreadCount: () => request<{ unread: number }>("/notifications/unread-count"),
  markRead: (ids?: number[]) => request<void>("/notifications/read", { method: "POST", body: { ids: ids ?? null } }),
  watchlist: () => request<ProductCard[]>("/watchlist"),
  watch: (id: number) => request<void>(`/watchlist/${id}`, { method: "PUT" }),
  unwatch: (id: number) => request<void>(`/watchlist/${id}`, { method: "DELETE" }),

  // catalogue
  categories: () => request<Category[]>("/categories"),
  products: (
    params: Record<string, string | number | undefined | null>,
    signal?: AbortSignal,
  ) => request<ProductList>(`/products${q(params)}`, { signal }),
  product: (id: number | string, signal?: AbortSignal) =>
    request<Product>(`/products/${id}`, { signal }),
  bids: (id: number | string, signal?: AbortSignal) =>
    request<Bid[]>(`/products/${id}/bids`, { signal }),
  similar: (id: number | string, signal?: AbortSignal) =>
    request<ProductCard[]>(`/products/${id}/similar`, { signal }),
  guidance: (id: number | string, signal?: AbortSignal) =>
    request<Guidance>(`/products/${id}/guidance`, { signal }),
  aiSearch: (query: string, signal?: AbortSignal) =>
    request<AiSearchResult>("/ai/search", { method: "POST", body: { q: query }, signal }),

  // bidding
  placeBid: (id: number, amount: number) =>
    request<BidResult>(`/products/${id}/bids`, { method: "POST", body: { amount } }),
  setProxy: (id: number, maxAmount: number) =>
    request<BidResult>(`/products/${id}/proxy`, { method: "PUT", body: { max_amount: maxAmount } }),
  myBids: () => request<MyBid[]>("/me/bids"),
  myWins: () => request<Order[]>("/me/wins"),
  payOrder: (id: number, cardNumber: string) =>
    request<unknown>(`/orders/${id}/pay`, { method: "POST", body: { card_number: cardNumber } }),

  // cart
  cart: () => request<Cart>("/cart"),
  addToCart: (productId: number, qty: number) =>
    request<Cart>("/cart", { method: "POST", body: { product_id: productId, qty } }),
  setCartQty: (productId: number, qty: number) =>
    request<Cart>(`/cart/${productId}`, { method: "PUT", body: { qty } }),
  removeFromCart: (productId: number) =>
    request<Cart>(`/cart/${productId}`, { method: "DELETE" }),
  checkout: (cardNumber: string) =>
    request<{ order_id: number; total: number; status: string }>("/checkout", {
      method: "POST",
      body: { card_number: cardNumber },
    }),
  orders: () => request<Order[]>("/orders"),

  // admin
  adminProducts: () => request<AdminListing[]>("/admin/products"),
  reseed: () => request<{ ok: boolean }>("/admin/reseed", { method: "POST" }),
  createProduct: (body: ProductInput) =>
    request<Product>("/admin/products", { method: "POST", body }),
  updateProduct: (id: number, body: ProductInput) =>
    request<Product>(`/admin/products/${id}`, { method: "PUT", body }),
  listingDraft: (notes: string) =>
    request<ListingDraft>("/admin/ai/listing", { method: "POST", body: { notes } }),
  pricingHelper: (body: { title: string; description: string; category_id: number | null }) =>
    request<PricingSuggestion>("/admin/ai/pricing", { method: "POST", body }),
};
