-- Safe to run many times.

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

-- For the greeting only. They never go to an AI model.
ALTER TABLE users ADD COLUMN IF NOT EXISTS name TEXT;
ALTER TABLE users ADD COLUMN IF NOT EXISTS nickname TEXT;
-- address is the first line. We do not turn an address or a PIN code into a position.
ALTER TABLE users ADD COLUMN IF NOT EXISTS address_line2 TEXT;
ALTER TABLE users ADD COLUMN IF NOT EXISTS pincode TEXT;
-- A food for when the mood is off, if the user told us one. Only the food, never the mood.
ALTER TABLE users ADD COLUMN IF NOT EXISTS comfort_food TEXT;

-- The demo wallet, in rupees of demo money. No limit means that the wallet is off.
ALTER TABLE users ADD COLUMN IF NOT EXISTS wallet_limit INTEGER;
ALTER TABLE users ADD COLUMN IF NOT EXISTS wallet_balance INTEGER NOT NULL DEFAULT 0 CHECK (wallet_balance >= 0);
ALTER TABLE users ADD COLUMN IF NOT EXISTS is_eval BOOLEAN NOT NULL DEFAULT FALSE;  -- made by /api/eval/token: never a wallet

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

-- Proof that a user saw this exact cart and bill. Works once, for 10 minutes.
CREATE TABLE IF NOT EXISTS confirmations (
    id         TEXT PRIMARY KEY,
    user_id    BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    cart_hash  TEXT NOT NULL,
    total      INTEGER NOT NULL,
    is_second  BOOLEAN NOT NULL,  -- TRUE for the extra "are you sure" above Rs 2,000
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,
    used_at    TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS confirmations_user ON confirmations(user_id);

-- There is no status column: status is calculated from placed_at.
CREATE TABLE IF NOT EXISTS orders (
    id              TEXT PRIMARY KEY,
    user_id         BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    restaurant_id   TEXT NOT NULL REFERENCES restaurants(id),
    confirmation_id TEXT NOT NULL UNIQUE REFERENCES confirmations(id),  -- one id, one order
    address         TEXT NOT NULL,
    item_total      INTEGER NOT NULL,
    delivery_fee    INTEGER NOT NULL,
    tax             INTEGER NOT NULL,
    total           INTEGER NOT NULL,
    prep_minutes    INTEGER NOT NULL,
    eta_minutes     INTEGER NOT NULL,
    placed_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    cancelled_at    TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS orders_user ON orders(user_id);

-- "wallet", "cash" (simulated cash on delivery) or NULL for a user without a wallet. The yes is for this way of paying.
ALTER TABLE confirmations ADD COLUMN IF NOT EXISTS payment TEXT CHECK (payment IN ('wallet', 'cash'));
ALTER TABLE orders ADD COLUMN IF NOT EXISTS payment TEXT CHECK (payment IN ('wallet', 'cash'));

-- How the user chose this order. Only this word, never the message. NULL: we do not know, or we may not learn.
ALTER TABLE orders ADD COLUMN IF NOT EXISTS chosen TEXT CHECK (chosen IN ('dish', 'dish_budget', 'restaurant', 'usual', 'genie'));
ALTER TABLE orders ADD COLUMN IF NOT EXISTS is_sample BOOLEAN NOT NULL DEFAULT FALSE;  -- made up, for "Try as a regular customer"
ALTER TABLE users ADD COLUMN IF NOT EXISTS has_sample_history BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE users ADD COLUMN IF NOT EXISTS learning BOOLEAN NOT NULL DEFAULT TRUE;

-- TRUE: lat and lng are the user's own place from the browser, rounded to about 100 metres. FALSE: the centre of the city.
ALTER TABLE users ADD COLUMN IF NOT EXISTS located BOOLEAN NOT NULL DEFAULT FALSE;

-- What Genie asked about, and the answer. The key is for example "dish:R055:Gulab Jamun". Only "yes" makes it a usual.
CREATE TABLE IF NOT EXISTS learned (
    user_id    BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    key        TEXT NOT NULL,
    status     TEXT NOT NULL CHECK (status IN ('asked', 'yes', 'no', 'deleted')),
    fact       JSONB,  -- what the user agreed to. Empty after a no or a delete
    changed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, key)
);

-- Name and price are copied, so an old order never changes when the menu does.
CREATE TABLE IF NOT EXISTS order_items (
    order_id   TEXT NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    dish_id    TEXT NOT NULL REFERENCES dishes(id),
    name       TEXT NOT NULL,
    unit_price INTEGER NOT NULL,
    quantity   INTEGER NOT NULL CHECK (quantity > 0),
    PRIMARY KEY (order_id, dish_id)
);

-- A new visit starts a new chat. The old ones stay in the history until the user deletes them.
CREATE TABLE IF NOT EXISTS chats (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id    BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    started_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS chats_user ON chats(user_id, id);

-- The messages of a chat. "user" rows are only what the person typed, so a yes can be checked against them.
CREATE TABLE IF NOT EXISTS chat_messages (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id    BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role       TEXT NOT NULL CHECK (role IN ('user', 'model', 'tool')),
    parts      JSONB NOT NULL,  -- kept as the LLM sent it, because it needs its signatures back
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS chat_messages_user ON chat_messages(user_id, id);
ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS chat_id BIGINT REFERENCES chats(id) ON DELETE CASCADE;
CREATE INDEX IF NOT EXISTS chat_messages_chat ON chat_messages(chat_id, id);

-- Messages from before there were chats: they become one earlier chat for each user.
INSERT INTO chats (user_id, started_at)
    SELECT m.user_id, min(m.created_at) FROM chat_messages m
    WHERE m.chat_id IS NULL AND NOT EXISTS (SELECT 1 FROM chats c WHERE c.user_id = m.user_id) GROUP BY m.user_id;
UPDATE chat_messages m SET chat_id = (SELECT min(c.id) FROM chats c WHERE c.user_id = m.user_id) WHERE m.chat_id IS NULL;

-- The Why Engine. One row per search, on purpose without the user and without the words they typed.
CREATE TABLE IF NOT EXISTS search_events (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    city       TEXT NOT NULL,
    found      BOOLEAN NOT NULL
);
CREATE INDEX IF NOT EXISTS search_events_time ON search_events(created_at);

-- How many dishes each rule removed from that search.
CREATE TABLE IF NOT EXISTS search_rejections (
    event_id BIGINT NOT NULL REFERENCES search_events(id) ON DELETE CASCADE,
    reason   TEXT NOT NULL,
    dishes   INTEGER NOT NULL CHECK (dishes > 0),
    PRIMARY KEY (event_id, reason)
);

-- How many chat messages each user sent on each day in India. "New chat" does not reset it.
CREATE TABLE IF NOT EXISTS chat_usage (
    user_id  BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    day      DATE NOT NULL,
    messages INTEGER NOT NULL,
    PRIMARY KEY (user_id, day)
);

-- How much voice each user used on each day in India.
CREATE TABLE IF NOT EXISTS voice_usage (
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    day     DATE NOT NULL,
    seconds INTEGER NOT NULL,
    letters INTEGER NOT NULL,
    PRIMARY KEY (user_id, day)
);

-- Login tries that did not succeed yet. Only a hash of the email, because it can be somebody who has no account.
CREATE TABLE IF NOT EXISTS login_tries (
    email_hash TEXT PRIMARY KEY,
    tries      INTEGER NOT NULL,
    last_try   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Where the order goes. The user can move to another city later. Orders from before this change have none.
ALTER TABLE orders ADD COLUMN IF NOT EXISTS lat DOUBLE PRECISION;
ALTER TABLE orders ADD COLUMN IF NOT EXISTS lng DOUBLE PRECISION;

-- What we paid Sarvam on each day in India, for all users together: 'voice' and 'chat'.
CREATE TABLE IF NOT EXISTS spending (
    day    DATE NOT NULL,
    what   TEXT NOT NULL,
    rupees NUMERIC NOT NULL,
    PRIMARY KEY (day, what)
);

-- How many demo users a visitor made in this hour. Only a hash of the internet address, deleted after the hour.
CREATE TABLE IF NOT EXISTS demo_visitors (
    visitor_hash TEXT PRIMARY KEY,
    users        INTEGER NOT NULL,
    first_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
