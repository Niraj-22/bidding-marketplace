export type Role = "buyer" | "admin";
export interface User {
  id: number;
  email: string;
  name: string;
  role: Role;
}

export type ListingType = "fixed" | "auction" | "auction_buy_now";
export type Phase = "fixed" | "scheduled" | "live" | "ended";
export type ProductStatus = "active" | "closed_sold" | "closed_unsold";

export interface Category {
  id: number;
  name: string;
  active_count: number;
  cover?: string | null;
}

export interface ProductCard {
  featured?: boolean;
  id: number;
  title: string;
  listing_type: ListingType;
  price: number | null;
  buy_now_price: number | null;
  starting_price: number | null;
  current_bid: number | null;
  bid_count: number;
  end_at: string | null;
  status: ProductStatus;
  stock: number | null;
  category: string | null;
  display_price: number | null;
  image: string | null;
}

export interface ProductList {
  items: ProductCard[];
  total: number;
  page: number;
  limit: number;
}

export interface Product {
  id: number;
  title: string;
  description: string;
  specs: Record<string, string>;
  tags: string[];
  category: string | null;
  category_id: number | null;
  listing_type: ListingType;
  phase: Phase;
  status: ProductStatus;
  images: string[];
  stock: number | null;
  price: number | null;
  server_time: string;
  created_at: string;
  starting_price?: number | null;
  min_increment?: number | null;
  buy_now_price?: number | null;
  buy_now_available?: boolean;
  start_at?: string | null;
  end_at?: string | null;
  current_bid?: number | null;
  bid_count?: number;
  min_next_bid?: number | null;
  leader?: string | null;
  is_leading?: boolean;
  has_reserve?: boolean;
  reserve_met?: boolean | null;
  my_max_bid?: number | null;
  is_winner?: boolean;
  can_edit?: boolean;
  watching?: boolean;
  seller?: { name: string; live_listings: number; completed_sales: number; is_you: boolean };
  reserve_price?: number | null;
}

export interface Bid {
  id?: number;
  amount: number;
  bidder: string;
  is_proxy: boolean;
  at: string;
}

export interface BidUpdateEvent {
  product_id: number;
  status: ProductStatus;
  current_bid: number | null;
  bid_count: number;
  end_at: string | null;
  extended?: boolean;
  new_bids?: Bid[];
  bought_now?: boolean;
}

export interface BidResult {
  accepted: boolean;
  leading: boolean;
  your_bid: number;
  auto_outbid?: boolean;
  current_bid: number;
  min_next_bid: number;
  bid_count: number;
  end_at: string;
  extended: boolean;
}

export interface Comparable {
  id: number;
  title: string;
  price: number;
  kind: string;
  dist?: number;
}

export interface PriceStats {
  n: number;
  median: number | null;
  p25: number | null;
  p75: number | null;
  min: number | null;
  max: number | null;
}

export interface Guidance {
  verdict: "low" | "fair" | "high" | null;
  source: "ai" | "statistics" | "none";
  reasoning: string[];
  suggested_max_bid: number | null;
  current_price: number | null;
  comparables: Comparable[];
  stats: PriceStats | null;
}

export interface PricingSuggestion {
  source: "ai" | "statistics" | "none";
  suggested_start: number | null;
  suggested_reserve: number | null;
  reasoning: string[];
  comparables: Comparable[];
  stats: PriceStats | null;
}

export interface Interpreted {
  keywords: string | string[] | null;
  category: string | number | null;
  min_price: number | null;
  max_price: number | null;
  listing_type: string | null;
}

export interface AiSearchResult {
  mode: "semantic" | "keyword";
  understood_by: "ai" | "rules";
  notice: string | null;
  interpreted: Interpreted;
  items: ProductCard[];
  total: number;
}

export interface CartLine {
  product_id: number;
  title: string;
  image: string | null;
  kind: "fixed" | "buy_now";
  unit_price: number;
  qty: number;
  line_total: number;
  stock: number | null;
  problem: string | null;
}
export interface Cart {
  items: CartLine[];
  total: number;
}

export interface OrderItem {
  product_id: number;
  title: string;
  qty: number;
  unit_price: number;
  image: string | null;
}
export interface Order {
  id: number;
  status: "pending_payment" | "paid" | string;
  total: number;
  created_at: string;
  paid_at: string | null;
  source?: "cart" | "auction_win";
  items: OrderItem[];
}

export interface MyBid {
  product_id: number;
  title: string;
  status: string;
  end_at: string | null;
  current_bid: number | null;
  my_best: number;
  leading: boolean;
  image: string | null;
}

export interface ProductInput {
  title: string;
  description: string;
  category_id: number | null;
  specs: Record<string, string>;
  tags: string[];
  images: string[];
  listing_type: ListingType;
  price?: number;
  stock?: number;
  starting_price?: number;
  reserve_price?: number | null;
  min_increment?: number;
  buy_now_price?: number | null;
  start_at?: string;
  end_at?: string;
}

export interface AdminListing {
  id: number;
  title: string;
  listing_type: ListingType;
  status: ProductStatus;
  price: number | null;
  stock: number | null;
  starting_price: number | null;
  reserve_price: number | null;
  current_bid: number | null;
  bid_count: number;
  end_at: string | null;
  category: string | null;
}

export interface Notification {
  id: number;
  kind: "outbid" | "won" | "lost" | "listing_sold" | "listing_unsold";
  message: string;
  product_id: number | null;
  image: string | null;
  created_at: string;
  read_at: string | null;
}

export interface NotificationList {
  items: Notification[];
  unread: number;
}

export interface ListingDraft {
  source: "ai" | "basic";
  title: string;
  description: string;
  category: string | null;
  category_id: number | null;
  tags: string[];
  specs: Record<string, string>;
}

export interface ChatDone {
  source: "ai" | "fallback";
  products: ProductCard[];
  cited: number[];
}
