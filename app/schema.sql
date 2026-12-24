-- Safe to run many times. Stage 2 adds confirmations and orders.

CREATE TABLE IF NOT EXISTS restaurants (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    city        TEXT NOT NULL,
    cuisine     TEXT NOT NULL,
    description TEXT NOT NULL,  -- untrusted text, never returned by the API
    lat         DOUBLE PRECISION NOT NULL,
    lng         DOUBLE PRECISION NOT NULL,
    rating      DOUBLE PRECISION NOT NULL,
    open_hours  TEXT NOT NULL,
    is_open     BOOLEAN NOT NULL,
    price_band  INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS dishes (
    id            TEXT PRIMARY KEY,
    restaurant_id TEXT NOT NULL REFERENCES restaurants(id),
    name          TEXT NOT NULL,
    veg_type      TEXT NOT NULL CHECK (veg_type IN ('veg', 'egg', 'nonveg')),
    jain_friendly BOOLEAN NOT NULL,
    spice_level   INTEGER NOT NULL,
    allergens     TEXT[],  -- empty list = no allergens, NULL = we do not know
    price         INTEGER NOT NULL CHECK (price >= 0),
    prep_minutes  INTEGER NOT NULL,
    rating        DOUBLE PRECISION NOT NULL
);
CREATE INDEX IF NOT EXISTS dishes_restaurant ON dishes(restaurant_id);

CREATE TABLE IF NOT EXISTS users (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email         TEXT UNIQUE,  -- NULL for users made by /api/eval/token
    password_hash TEXT,
    diet          TEXT NOT NULL CHECK (diet IN ('veg', 'jain', 'eggetarian', 'nonveg')),
    allergens     TEXT[] NOT NULL DEFAULT '{}',
    city          TEXT NOT NULL,
    address       TEXT NOT NULL,
    lat           DOUBLE PRECISION NOT NULL,
    lng           DOUBLE PRECISION NOT NULL,
    budget        INTEGER,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS tokens (
    token_hash TEXT PRIMARY KEY,  -- we store only a hash, never the token
    user_id    BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL
);

-- One cart per user, holding dishes from one restaurant at a time.
CREATE TABLE IF NOT EXISTS carts (
    user_id       BIGINT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    restaurant_id TEXT REFERENCES restaurants(id)
);

CREATE TABLE IF NOT EXISTS cart_items (
    user_id  BIGINT NOT NULL REFERENCES carts(user_id) ON DELETE CASCADE,
    dish_id  TEXT NOT NULL REFERENCES dishes(id),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    PRIMARY KEY (user_id, dish_id)
);
