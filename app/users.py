"""Sign up, log in, tokens and profiles."""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from psycopg.errors import UniqueViolation

from app.db import transaction
from app.errors import ServiceError
from app.safety import clean_allergens

LOGIN_TOKEN_LIFE = timedelta(days=7)
# Judges use eval tokens, so these last until the end of 5 Feb 2027 in India.
EVAL_TOKENS_EXPIRE = datetime.fromisoformat("2027-02-06T00:00:00+05:30")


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


def create_user(profile, expires_at, email=None, password=None, address=None):
    """Create a user with an empty cart and return a token for them."""
    with transaction() as conn:
        city = find_city(conn, profile.city)
        try:
            user = conn.execute(
                "INSERT INTO users (email, password_hash, diet, allergens, city, address, lat, lng, budget) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                (email, password and hash_password(password), profile.diet, clean_allergens(profile.allergens),
                 city["city"], address or f"{city['city']} city centre", city["lat"], city["lng"], profile.budget),
            ).fetchone()
        except UniqueViolation:
            raise ServiceError("email_taken", "An account with this email already exists")
        conn.execute("INSERT INTO carts (user_id) VALUES (%s)", (user["id"],))
        return new_token(conn, user["id"], expires_at)


def create_eval_user(profile):
    return create_user(profile, EVAL_TOKENS_EXPIRE)


def signup(form):
    return create_user(form, login_expiry(), form.email.strip().lower(), form.password, form.address)


def login(form):
    with transaction() as conn:
        user = conn.execute("SELECT id, password_hash FROM users WHERE email = %s",
                            (form.email.strip().lower(),)).fetchone()
        correct = password_matches(form.password, user["password_hash"] if user else DUMMY_HASH)
        if not (user and correct):
            raise ServiceError("bad_login", "Wrong email or password", 401)
        return new_token(conn, user["id"], login_expiry())


def user_from_token(token):
    """Return the user who owns this token, or None if it is unknown or expired."""
    with transaction() as conn:
        return conn.execute("SELECT u.* FROM users u JOIN tokens t ON t.user_id = u.id "
                            "WHERE t.token_hash = %s AND t.expires_at > now()",
                            (hash_token(token),)).fetchone()


def update_profile(user, changes):
    """Change only the fields that were sent."""
    new = {**user, **changes.model_dump(exclude_unset=True)}
    with transaction() as conn:
        if changes.city is not None:
            new.update(find_city(conn, changes.city))
        new["allergens"] = clean_allergens(new["allergens"])
        return conn.execute(
            "UPDATE users SET diet = %(diet)s, allergens = %(allergens)s, city = %(city)s, address = %(address)s, "
            "lat = %(lat)s, lng = %(lng)s, budget = %(budget)s WHERE id = %(id)s RETURNING *", new).fetchone()
