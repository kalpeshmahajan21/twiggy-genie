"""Shapes of everything that goes in and out. The MCP server will reuse these."""
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field, field_validator

from app.hindi_food import to_english

Diet = Literal["veg", "jain", "eggetarian", "nonveg"]

# Limits shared by the API and the MCP tools.
Rupees = Annotated[int, Field(gt=0)]
Minutes = Annotated[int, Field(gt=0)]
Stars = Annotated[float, Field(ge=0, le=5)]
Spice = Annotated[int, Field(ge=0, le=5)]
Quantity = Annotated[int, Field(ge=0, le=99)]
Limit = Annotated[int, Field(ge=1, le=20)]



def one_line(text):
    """Text from a user in one line, without invisible signs. Empty becomes None. Hindi needs the two joiners."""
    if not isinstance(text, str):
        return text
    return " ".join("".join(sign if sign.isprintable() or sign in "\u200c\u200d" else " " for sign in text).split()) or None


# ---------- Users ----------

Name = Annotated[Annotated[str, Field(max_length=40)] | None, BeforeValidator(one_line)]
Nickname = Annotated[Annotated[str, Field(max_length=30)] | None, BeforeValidator(one_line)]
AddressLine2 = Annotated[Annotated[str, Field(max_length=140)] | None, BeforeValidator(one_line)]
Pincode = Annotated[Annotated[str, Field(pattern=r"^[1-9][0-9]{5}$")] | None, BeforeValidator(one_line)]  # 6 digits, the first is not 0

class EvalProfile(BaseModel):
    diet: Diet
    allergens: list[str] = []
    city: str
    budget: Rupees | None = None


class Signup(EvalProfile):
    email: str = Field(max_length=254, pattern=r"^\s*[^@\s]+@[^@\s]+\.[^@\s]+\s*$")
    password: str = Field(min_length=8, max_length=128)
    address: str = Field(min_length=1, max_length=300)
    address_line2: AddressLine2 = None
    pincode: Pincode = None
    name: Name = None
    nickname: Nickname = None


class Login(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)


class ProfileUpdate(BaseModel):
    """Only the fields that are sent get changed. Budget, comfort_food, wallet_limit, the names, line 2 and the PIN may be null, which clears them."""
    diet: Diet | None = None
    allergens: list[str] | None = None
    city: str | None = None
    address: str | None = Field(default=None, min_length=1, max_length=300)
    address_line2: AddressLine2 = None
    pincode: Pincode = None
    name: Name = None
    nickname: Nickname = None
    budget: Rupees | None = None
    comfort_food: str | None = Field(default=None, max_length=100, description="Only the name of a food. null deletes it")

    wallet_limit: int | None = Field(default=None, gt=0, le=100_000, description="Rupees of demo money. null turns the demo wallet off")

    learning: bool | None = Field(default=None, description="false: Genie learns nothing from orders and uses nothing it learned")

    @field_validator("diet", "allergens", "city", "address", "learning")
    @classmethod
    def not_null(cls, value):
        if value is None:
            raise ValueError("cannot be null")
        return value


class Token(BaseModel):
    token: str


class Profile(BaseModel):
    id: int
    email: str | None
    diet: Diet
    allergens: list[str]
    city: str
    address: str = Field(description="The first line")
    address_line2: str | None
    pincode: str | None
    name: str | None
    nickname: str | None
    lat: float
    lng: float
    budget: int | None
    comfort_food: str | None
    wallet_limit: int | None = Field(description="null if the demo wallet is off")
    wallet_balance: int | None = Field(description="Demo money in rupees. No real money")
    learning: bool
    located: bool = Field(description="True if lat and lng are the user's own place, rounded to about 100 metres")


class MyPlace(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class PlaceAnswer(BaseModel):
    delivers: bool = Field(description="False: no city of ours is within 40 km, and nothing was saved")
    city: str | None
    message: str


class LearnedFact(BaseModel):
    key: str = Field(description="Send this to delete it")
    text: str
    reason: str
    saved: bool = Field(description="True after the user said yes: it is a usual")
    is_sample: bool = Field(description="True if it comes only from the made-up sample history")


class Learned(BaseModel):
    on: bool
    facts: list[LearnedFact]


# ---------- Restaurants and dishes ----------

class SearchFilters(BaseModel):
    query: str | None = Field(default=None, max_length=100, description="Words from a dish, restaurant or cuisine name")
    cuisine: str | None = Field(default=None, max_length=50)
    veg_only: bool = False
    max_price: Rupees | None = Field(default=None, description="Most a dish may cost. Defaults to the profile budget")
    min_rating: Stars | None = Field(default=None, description="Lowest restaurant rating")
    max_eta_minutes: Minutes | None = None
    min_spice: Spice | None = None
    max_spice: Spice | None = None
    limit: Limit = 10

    @field_validator("query")
    @classmethod
    def use_english_letters(cls, query):
        return query and to_english(query)


class Restaurant(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    price_band: int
    open_hours: str
    is_open: bool
    travel_minutes: int
    distance_km: float | None = Field(default=None, description="Only for a user who shared a location")


class Dish(BaseModel):
    id: str
    name: str
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: int
    allergens: list[str] | None = Field(description="null means unknown")
    price: int
    rating: float
    prep_minutes: int
    eta_minutes: int


class SearchHit(Restaurant):
    matching_dishes: list[Dish]


class Removed(BaseModel):
    """How many matching dishes each rule took out. One dish can be counted under several rules."""
    matching: int = Field(description="Dishes that fit the words and cuisine. 0 means this city has none")
    diet: int
    allergen: int
    price: int
    eta: int
    spice: int
    closed: int
    rating: int


class OverLimit(BaseModel):
    limit: int = Field(description="The price limit this search used")
    cheapest: int = Field(description="Lowest price of a dish that is fine except for the price")


class SimilarDish(BaseModel):
    name: str
    price: int


class CloseDish(Dish):
    restaurant_id: str
    restaurant: str = Field(description="Name of the restaurant")


class SearchResult(BaseModel):
    restaurants: list[SearchHit]
    within_km: int | None = Field(default=None, description="With a location: the search stopped at this distance, because it found something")
    removed: Removed | None = Field(description="Only set when nothing was found: why dishes were left out")
    no_match: str | None = Field(description="Only set when no name in this city matches. No filter was the reason")
    close_dishes: list[CloseDish] = Field(description="Only with no_match: up to 2 close dishes that this user can order. "
                                                      "Offer them, and add one only after the user agrees")
    over_limit: OverLimit | None = Field(description="Only set when nothing was found and some dishes only cost too much")
    similar: SimilarDish | None = Field(description="Only set when nothing was found: a different dish with a similar name")
    best_deals: list[CloseDish] = Field(description="For each dish and size that was found more than once: the lowest price, then the "
                                                    "better rating, then the faster one. Prefer these, unless the user wants "
                                                    "another restaurant")


class MenuDish(Dish):
    can_order: bool
    blocked_reasons: list[str]


class Menu(BaseModel):
    restaurant: Restaurant
    dishes: list[MenuDish]


# ---------- Cart ----------

class AddToCart(BaseModel):
    dish_id: str
    quantity: Quantity = 1
    mode: Literal["add", "set"] = Field(
        default="add", description="add: increase the quantity. set: make it exactly this many, 0 removes the dish")
    replace_cart: bool = Field(
        default=False, description="Always empty the whole cart first, so only this dish is left")


class CartItem(BaseModel):
    dish_id: str
    name: str
    rating: float | None = Field(default=None, description="Rating of this dish.")
    unit_price: int
    quantity: int
    line_total: int


class Cart(BaseModel):
    restaurant: Restaurant | None
    items: list[CartItem]
    item_total: int
    delivery_fee: int
    tax: int
    total: int
    eta_minutes: int | None


class RestaurantOnScreen(Restaurant):
    km: float = Field(description="From the user's location, or from the city centre without one")


class CartOnScreen(Cart):
    """The cart for our website. The MCP tools send Cart."""
    restaurant: RestaurantOnScreen | None


# ---------- Orders ----------

Payment = Literal["wallet", "cash"]


class PreviewRequest(BaseModel):
    payment: Payment | None = Field(default=None, description="Only for users with a demo wallet. The default is wallet. "
                                                              "cash is simulated cash on delivery")
    budget: Rupees | None = Field(default=None, description="Budget the user just stated. Defaults to the profile budget")


class WalletBill(BaseModel):
    """Demo money only. No real payment."""
    payment: Payment
    balance: int = Field(description="Demo money now")
    balance_after: int | None = Field(description="Demo money after this order. null if it is not enough")
    enough: bool = Field(description="If false, do not ask for a yes. Offer payment cash, or adding demo money")
    limit: int = Field(description="Adding demo money fills the wallet up to this")


class OtherOffer(BaseModel):
    dish_id: str
    name: str
    restaurant: str
    total: int
    rating: float
    minutes_later: int = Field(description="Below 0 means faster than this bill")


class Deal(BaseModel):
    is_best: bool = Field(description="True if no other open restaurant has the same dishes and sizes for less")
    same_size: bool = Field(description="False: other is another size, so it is not a better deal")
    total: int
    rating: float
    other: OtherOffer


class Preview(Cart):
    wallet: WalletBill | None = Field(description="null for a user without a demo wallet")
    deal: Deal | None = Field(description="The best other offer in this city. Tell the user, but never switch by yourself")
    address: str
    budget: int | None  # the budget this bill was checked against
    budget_warning: str | None
    confirmation_id: str
    expires_at: datetime


class PlaceOrder(BaseModel):
    confirmation_id: str = Field(max_length=100, description="The id from preview_order, sent after the user says yes")


class Place(BaseModel):
    lat: float
    lng: float


class DeliveryMap(BaseModel):
    simulated: Literal[True] = Field(description="There is no real rider. The position only depends on the time")
    restaurant: Place
    home: Place
    rider: Place


class Order(BaseModel):
    id: str
    status: Literal["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"]
    restaurant_name: str
    items: list[CartItem]
    item_total: int
    delivery_fee: int
    tax: int
    total: int
    address: str
    placed_at: datetime
    eta_minutes: int
    minutes_left: int
    map: DeliveryMap | None = Field(description="null for a cancelled order")
    payment: Payment | None = Field(description="null for a user without a demo wallet")
    is_sample: bool = Field(default=False, description="A made-up order from the sample history")
    refunded: int = Field(description="Demo money that went back to the wallet when this order was cancelled")
    wallet_left: int | None = Field(default=None, description="Only in the answer to cancel_order: the demo money after the refund")


class PlaceResult(BaseModel):
    status: Literal["placed", "needs_second_confirmation"]
    message: str
    order: Order | None = None
    confirmation_id: str | None = Field(default=None, description="New id to send if a second confirmation is needed")
    wallet: WalletBill | None = Field(default=None, description="Only with needs_second_confirmation and a demo wallet")
    wallet_left: int | None = Field(default=None, description="Demo money left after this order was paid from the wallet")


# ---------- Chat ----------

class Usual(BaseModel):
    dish_id: str
    name: str
    restaurant: str
    price: int
    quantity: int
    times_ordered: int
    can_order: bool = Field(description="Checked now: allergies, diet, budget, city and opening")
    reasons: list[str]


class SuggestedDish(BaseModel):
    dish_id: str
    name: str
    restaurant: str
    price: int
    rating: float
    eta_minutes: int
    distance_km: float | None = Field(default=None, description="Only for a user who shared a location")


class Suggestions(BaseModel):
    usual: Usual | None = Field(description="The usual the user agreed to, or the dish ordered most, at least twice")
    meal: str = Field(description="breakfast, lunch, snacks, dinner or late night, by the clock in India")
    dishes: list[SuggestedDish] = Field(description="Up to 3 dishes for this meal that this user can order now")


class ReasonTotal(BaseModel):
    reason: str = Field(description="The rule that removed dishes: price, allergen, diet, eta, spice, closed or rating")
    searches: int
    dishes: int


class CityTotal(BaseModel):
    city: str
    searches: int
    nothing_found: int | None


class Insights(BaseModel):
    """Only totals. A number below smallest_group is hidden: it is null, or its row is missing."""
    days: int
    smallest_group: int
    searches: int | None
    nothing_found: int | None
    reasons: list[ReasonTotal]
    cities: list[CityTotal]


class SpeakText(BaseModel):
    text: str = Field(min_length=1, max_length=1500)


class ChatMessage(BaseModel):
    message: str = Field(max_length=1000)
    dish_id: str | None = Field(default=None, max_length=20, description="The dish that the user pressed on the screen")
    chat_id: int | None = Field(default=None, description="From POST /api/chats. Without it the newest chat is used")
    order_id: str | None = Field(default=None, max_length=20, description="An earlier order of this user, to order it again")
    voice: bool = Field(default=False, description="The answer is read aloud, so we start its sound at once")
    interrupted_at: float | None = Field(default=None, ge=0, le=1, description="The user talked over Genie: how much of her answer was said")

    @field_validator("message")
    @classmethod
    def not_empty(cls, value):
        value = value.replace("\x00", "").strip()
        if not value:
            raise ValueError("cannot be empty")
        return value


class ChatLine(BaseModel):
    role: Literal["user", "assistant"]
    text: str


class ChatHistory(BaseModel):
    messages: list[ChatLine]


class NewChat(BaseModel):
    id: int


class ChatSummary(BaseModel):
    id: int
    started_at: datetime
    first_words: str


class ChatList(BaseModel):
    chats: list[ChatSummary]


class PastItem(BaseModel):
    dish_id: str
    name: str
    quantity: int


class PastOrder(BaseModel):
    id: str
    status: Literal["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"]
    restaurant_name: str
    items: list[PastItem]
    total: int
    placed_at: datetime
    is_sample: bool


class OrderHistory(BaseModel):
    orders: list[PastOrder]


# ---------- Home page ----------

class HomeDish(BaseModel):
    dish_id: str
    name: str
    restaurant: str
    veg_type: Literal["veg", "egg", "nonveg"]
    price: int
    rating: float
    eta_minutes: int
    distance_km: float | None = Field(description="Only for a user who shared a location")


class BestPrice(HomeDish):
    saving: int = Field(description="Rupees less than the next cheapest restaurant, for the same dish and size")
    other_restaurant: str


class HomeRestaurant(Restaurant):
    photo_dishes: list[str] = Field(description="One or two of its own dishes that this user can order")


class Home(BaseModel):
    city: str
    located: bool
    best_price: BestPrice | None
    dishes: list[HomeDish]
    dishes_within_km: int | None = Field(description="The distance that was really used. null without a location")
    restaurants: list[HomeRestaurant]
    restaurants_within_km: int | None
