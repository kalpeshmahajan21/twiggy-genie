"""Sign up, log in, tokens and profiles."""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from psycopg.errors import UniqueViolation

from app import location, mood, sample_history, wallet
from app.db import transaction
from app.errors import ServiceError
from app.models import EvalProfile
from app.safety import clean_allergens

LOGIN_TOKEN_LIFE = timedelta(days=7)
LOGIN_TRIES = 5  # wrong passwords for one email
LOGIN_WAIT_MINUTES = 15
DEMO_USERS_PER_HOUR = 10  # for one visitor
# Judges use eval tokens, so these last until the end of 5 Feb 2027 in India.
EVAL_TOKENS_EXPIRE = datetime.fromisoformat("2027-02-06T00:00:00+05:30")


ABOUT = ("name", "nickname", "address_line2", "pincode")  # all optional
CITY_NAMES = {"bangalore": "bengaluru", "bombay": "mumbai", "madras": "chennai", "new delhi": "delhi"}


def login_expiry():
    return datetime.now(timezone.utc) + LOGIN_TOKEN_LIFE


def hash_password(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}:{digest.hex()}"


def password_matches(password, stored):
    salt, digest = stored.split(":")
    attempt = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
    return hmac.compare_digest(attempt.hex(), digest)


# Used when the email is unknown, so both kinds of failed login take the same time.
DUMMY_HASH = hash_password("not a real password")


def hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


def new_token(conn, user_id, expires_at):
    token = secrets.token_urlsafe(32)
    conn.execute("INSERT INTO tokens (token_hash, user_id, expires_at) VALUES (%s, %s, %s)",
                 (hash_token(token), user_id, expires_at))
    return token


def find_city(conn, name):
    """Return the city and its centre: the average position of its restaurants."""
    asked = name.strip().lower()
    city = conn.execute(
        "SELECT city, avg(lat) AS lat, avg(lng) AS lng FROM restaurants "
        "WHERE lower(city) = %s GROUP BY city", (CITY_NAMES.get(asked, asked),)).fetchone()
    if city is None:
        raise ServiceError("unknown_city", f"We do not deliver in {name}", 422)
    return city


def create_user(profile, expires_at, email=None, password=None, address=None, wallet_limit=None, is_eval=False, regular=False, about=None):
    """Create a user with an empty cart and return a token for them. about: the name, the nickname, line 2 of the address and the PIN code."""
    about = about or {}
    with transaction() as conn:
        city = find_city(conn, profile.city)
        try:
            user = conn.execute(
                "INSERT INTO users (email, password_hash, diet, allergens, city, address, lat, lng, budget, "
                "wallet_limit, wallet_balance, is_eval, has_sample_history, name, nickname, address_line2, pincode) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING *",
                (email, password and hash_password(password), profile.diet, clean_allergens(profile.allergens),
                 city["city"], address or f"{city['city']} city centre", city["lat"], city["lng"], profile.budget,
                 wallet_limit, wallet_limit or 0, is_eval, regular, *(about.get(field) for field in ABOUT)),
            ).fetchone()
        except UniqueViolation:
            raise ServiceError("email_taken", "An account with this email already exists")
        conn.execute("INSERT INTO carts (user_id) VALUES (%s)", (user["id"],))
        if regular:
            sample_history.make(conn, user, datetime.now(timezone.utc))
        return new_token(conn, user["id"], expires_at)


def create_eval_user(profile):
    return create_user(profile, EVAL_TOKENS_EXPIRE, is_eval=True)


def signup(form):
    return create_user(form, login_expiry(), form.email.strip().lower(), form.password, form.address, about=form.model_dump(include=set(ABOUT)))


def create_demo_user(address, regular=False):
    """A new private user for "Try the demo", so two visitors never share a cart. It starts with demo money.

    regular: with 30 days of sample orders, for "Try as a regular customer"."""
    count_demo(address)
    return create_user(EvalProfile(diet="nonveg", city="Bengaluru"), login_expiry(), wallet_limit=wallet.START_LIMIT, regular=regular)


def count_demo(address):
    """Count the demo users of this internet address. After 10, wait until the hour is over."""
    with transaction() as conn:
        conn.execute("DELETE FROM demo_visitors WHERE first_at <= now() - interval '1 hour'")
        counted = conn.execute(
            "INSERT INTO demo_visitors (visitor_hash, users) VALUES (%s, 1) ON CONFLICT (visitor_hash) DO UPDATE "
            "SET users = demo_visitors.users + 1 WHERE demo_visitors.users < %s RETURNING users",
            (hash_token(address), DEMO_USERS_PER_HOUR)).fetchone()
    if counted is None:
        raise ServiceError("too_many_demos", f"You made {DEMO_USERS_PER_HOUR} demo users in one hour, which is the limit. "
                                             "Please try again in an hour, or create an account", 429)


def count_login(email):
    """Count this try before we look at the password. After 5 wrong ones, wait 15 minutes.

    It works the same for an email we do not know, so nobody learns which emails exist."""
    with transaction() as conn:
        conn.execute("DELETE FROM login_tries WHERE last_try <= now() - make_interval(mins => %s)", (LOGIN_WAIT_MINUTES,))
        counted = conn.execute(
            "INSERT INTO login_tries (email_hash, tries) VALUES (%s, 1) ON CONFLICT (email_hash) DO UPDATE "
            "SET tries = login_tries.tries + 1, last_try = now() WHERE login_tries.tries < %s RETURNING tries",
            (hash_token(email), LOGIN_TRIES)).fetchone()
    if counted is None:
        raise ServiceError("too_many_tries", f"Too many wrong passwords. Please wait {LOGIN_WAIT_MINUTES} minutes and try again", 429)


def login(form):
    email = form.email.strip().lower()
    count_login(email)
    with transaction() as conn:
        user = conn.execute("SELECT id, password_hash FROM users WHERE email = %s", (email,)).fetchone()
        correct = password_matches(form.password, user["password_hash"] if user else DUMMY_HASH)
        if not (user and correct):
            raise ServiceError("bad_login", "Wrong email or password", 401)
        conn.execute("DELETE FROM login_tries WHERE email_hash = %s", (hash_token(email),))
        return new_token(conn, user["id"], login_expiry())


def user_from_token(token):
    """Return the user who owns this token, or None if it is unknown or expired."""
    with transaction() as conn:
        return conn.execute("SELECT u.* FROM users u JOIN tokens t ON t.user_id = u.id "
                            "WHERE t.token_hash = %s AND t.expires_at > now()",
                            (hash_token(token),)).fetchone()


def update_profile(user, changes):
    """Change only the fields that were sent. A new wallet limit also sets the balance, the same limit changes nothing."""
    if changes.wallet_limit and user["is_eval"]:
        raise ServiceError("no_wallet", "Users of /api/eval/token have no wallet", 403)
    new = {**user, **changes.model_dump(exclude_unset=True, exclude={"city"})}
    with transaction() as conn:
        if changes.city is not None:
            city = find_city(conn, changes.city)
            if not user["located"]:
                new.update(city)
            elif city["city"] != user["city"]:  # the form always sends the city, and the same city must not end the location
                location.clean_orders(conn, user)
                new.update({**city, "located": False})
                if new["address"].startswith("Near your location"):
                    new["address"] = f"{city['city']} city centre"
        if changes.comfort_food is not None:
            new["comfort_food"] = mood.clean_food(changes.comfort_food)
        new["allergens"] = clean_allergens(new["allergens"])
        saved = conn.execute(
            "UPDATE users SET diet = %(diet)s, allergens = %(allergens)s, city = %(city)s, address = %(address)s, "
            "name = %(name)s, nickname = %(nickname)s, address_line2 = %(address_line2)s, pincode = %(pincode)s, "
            "lat = %(lat)s, lng = %(lng)s, located = %(located)s, budget = %(budget)s, "
            "comfort_food = %(comfort_food)s, learning = %(learning)s, wallet_limit = %(wallet_limit)s, wallet_balance = CASE "
            "WHEN %(wallet_limit)s::integer IS NULL OR wallet_limit = %(wallet_limit)s THEN wallet_balance ELSE %(wallet_limit)s END "
            "WHERE id = %(id)s RETURNING *", new).fetchone()
        return wallet.in_profile(saved)
