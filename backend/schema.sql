-- Marketplace schema. Idempotent: safe to run on every start.
-- Money is stored as whole rupees (INR) in integer columns, never floats.
-- Business invariants live in the database (CHECK / UNIQUE) so no code path can break them.

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS users (
    id            bigserial PRIMARY KEY,
    email         text        NOT NULL,
    name          text        NOT NULL,
    password_hash text        NOT NULL,
    role          text        NOT NULL DEFAULT 'buyer' CHECK (role IN ('buyer', 'admin')),
    created_at    timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS users_email_key ON users (lower(email));

CREATE TABLE IF NOT EXISTS categories (
    id   serial PRIMARY KEY,
    name text NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS products (
    id            bigserial PRIMARY KEY,
    seller_id     bigint  NOT NULL REFERENCES users (id),
    category_id   integer NOT NULL REFERENCES categories (id),
    title         text    NOT NULL CHECK (length(title) BETWEEN 3 AND 200),
    description   text    NOT NULL DEFAULT '',
    specs         jsonb   NOT NULL DEFAULT '{}'::jsonb,
    tags          text[]  NOT NULL DEFAULT '{}',

    listing_type  text    NOT NULL CHECK (listing_type IN ('fixed', 'auction', 'auction_buy_now')),
    price         integer CHECK (price > 0),               -- fixed-price listings only
    stock         integer NOT NULL DEFAULT 1 CHECK (stock >= 0),  -- never oversold

    -- auction configuration
    starting_price integer CHECK (starting_price > 0),
    reserve_price  integer,
    min_increment  integer CHECK (min_increment > 0),
    buy_now_price  integer,
    start_at       timestamptz,
    end_at         timestamptz,

    -- auction state (only ever written inside the bidding transaction)
    current_bid   integer,
    leader_id     bigint REFERENCES users (id),
    bid_count     integer NOT NULL DEFAULT 0,
    status        text    NOT NULL DEFAULT 'active'
                  CHECK (status IN ('active', 'closed_sold', 'closed_unsold')),

    embedding     vector(384),
    featured      boolean     NOT NULL DEFAULT false,   -- the editor's pick for the home page cover
    created_at    timestamptz NOT NULL DEFAULT now(),

    CONSTRAINT products_fixed_shape CHECK (
        listing_type <> 'fixed' OR (
            price IS NOT NULL AND starting_price IS NULL AND reserve_price IS NULL
            AND min_increment IS NULL AND buy_now_price IS NULL
            AND start_at IS NULL AND end_at IS NULL AND current_bid IS NULL)),
    CONSTRAINT products_auction_shape CHECK (
        listing_type = 'fixed' OR (
            price IS NULL AND starting_price IS NOT NULL AND min_increment IS NOT NULL
            AND start_at IS NOT NULL AND end_at IS NOT NULL AND end_at > start_at)),
    CONSTRAINT products_buy_now_shape CHECK (
        (listing_type = 'auction_buy_now') = (buy_now_price IS NOT NULL)),
    CONSTRAINT products_buy_now_above_start CHECK (
        buy_now_price IS NULL OR buy_now_price > starting_price),
    CONSTRAINT products_reserve_above_start CHECK (
        reserve_price IS NULL OR reserve_price >= starting_price),
    CONSTRAINT products_leader_matches_bid CHECK ((current_bid IS NULL) = (leader_id IS NULL))
);
-- databases created before the featured flag existed get it on the next start
ALTER TABLE products ADD COLUMN IF NOT EXISTS featured boolean NOT NULL DEFAULT false;
CREATE INDEX IF NOT EXISTS products_status_end_idx ON products (status, end_at);
CREATE INDEX IF NOT EXISTS products_category_idx ON products (category_id);
CREATE INDEX IF NOT EXISTS products_fts_idx ON products
    USING gin (to_tsvector('english', title || ' ' || description));
CREATE INDEX IF NOT EXISTS products_embedding_idx ON products
    USING hnsw (embedding vector_cosine_ops);

CREATE TABLE IF NOT EXISTS product_images (
    id         bigserial PRIMARY KEY,
    product_id bigint  NOT NULL REFERENCES products (id) ON DELETE CASCADE,
    url        text    NOT NULL,
    position   integer NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS product_images_product_idx ON product_images (product_id, position);

-- Every accepted bid. UNIQUE (product_id, amount) is the last line of defence against two
-- equal bids both being accepted, even if some code path forgot to take the row lock.
CREATE TABLE IF NOT EXISTS bids (
    id         bigserial PRIMARY KEY,
    product_id bigint      NOT NULL REFERENCES products (id) ON DELETE CASCADE,
    bidder_id  bigint      NOT NULL REFERENCES users (id),
    amount     integer     NOT NULL CHECK (amount > 0),
    is_proxy   boolean     NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT bids_product_amount_key UNIQUE (product_id, amount)
);
CREATE INDEX IF NOT EXISTS bids_product_idx ON bids (product_id, amount DESC);
CREATE INDEX IF NOT EXISTS bids_bidder_idx ON bids (bidder_id);

-- A buyer's private maximum for proxy bidding (optional feature).
CREATE TABLE IF NOT EXISTS proxy_bids (
    product_id bigint      NOT NULL REFERENCES products (id) ON DELETE CASCADE,
    bidder_id  bigint      NOT NULL REFERENCES users (id),
    max_amount integer     NOT NULL CHECK (max_amount > 0),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (product_id, bidder_id)
);

CREATE TABLE IF NOT EXISTS cart_items (
    user_id    bigint  NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    product_id bigint  NOT NULL REFERENCES products (id) ON DELETE CASCADE,
    qty        integer NOT NULL CHECK (qty > 0),
    PRIMARY KEY (user_id, product_id)
);

CREATE TABLE IF NOT EXISTS orders (
    id         bigserial PRIMARY KEY,
    buyer_id   bigint      NOT NULL REFERENCES users (id),
    source     text        NOT NULL CHECK (source IN ('cart', 'auction_win')),
    status     text        NOT NULL DEFAULT 'pending_payment'
               CHECK (status IN ('pending_payment', 'paid')),
    total      integer     NOT NULL CHECK (total >= 0),
    -- set for auction wins: guarantees one order per won auction
    auction_product_id bigint UNIQUE REFERENCES products (id),
    created_at timestamptz NOT NULL DEFAULT now(),
    paid_at    timestamptz
);
CREATE INDEX IF NOT EXISTS orders_buyer_idx ON orders (buyer_id, created_at DESC);

CREATE TABLE IF NOT EXISTS order_items (
    id         bigserial PRIMARY KEY,
    order_id   bigint  NOT NULL REFERENCES orders (id) ON DELETE CASCADE,
    product_id bigint  NOT NULL REFERENCES products (id),
    qty        integer NOT NULL CHECK (qty > 0),
    unit_price integer NOT NULL CHECK (unit_price > 0)
);
CREATE INDEX IF NOT EXISTS order_items_order_idx ON order_items (order_id);

-- A buyer's saved items.
CREATE TABLE IF NOT EXISTS watchlist (
    user_id    bigint      NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    product_id bigint      NOT NULL REFERENCES products (id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, product_id)
);

-- In-app notifications, written in the same transaction as the event they describe
-- (an outbid bid, an auction closing), so a rolled-back bid never notifies anyone.
CREATE TABLE IF NOT EXISTS notifications (
    id         bigserial   PRIMARY KEY,
    user_id    bigint      NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    product_id bigint      REFERENCES products (id) ON DELETE CASCADE,
    kind       text        NOT NULL
               CHECK (kind IN ('outbid', 'won', 'lost', 'listing_sold', 'listing_unsold')),
    message    text        NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    read_at    timestamptz
);
CREATE INDEX IF NOT EXISTS notifications_user_idx ON notifications (user_id, created_at DESC);
