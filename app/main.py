"""HTTP routes. They only pass requests to the service functions; every rule lives there."""
import os
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Query, Request, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app import agent, carts, catalog, chat_store, home, learned, live_speech, location, order_updates, orders, speech, suggestions, users, wallet, why_engine
from app.db import close_pool
from app.errors import ServiceError
from app.mcp_server import create_mcp_app, mcp
from app.models import (AddToCart, Cart, CartOnScreen, ChatHistory, ChatList, ChatMessage, EvalProfile, Home, Insights, Learned, Login, Menu, MyPlace,
                        NewChat, Order, OrderHistory, PlaceAnswer, PlaceOrder, PlaceResult, Preview, PreviewRequest, Profile, ProfileUpdate,
                        SearchFilters, SearchResult, Signup, SpeakText, Suggestions, Token)
from app.timing import ServerTiming, show_in_logs


show_in_logs()
mcp_app = create_mcp_app()


@asynccontextmanager
async def lifespan(app):
    # A mounted app cannot start itself, so the MCP session manager is started here.
    async with mcp.session_manager.run():
        yield
    close_pool()


app = FastAPI(title="CraveGenie, the AI ordering assistant for Twiggy", lifespan=lifespan)

# Only our own website may call the API from a browser.
WEB_ORIGINS = os.environ.get("WEB_ORIGINS", "http://localhost:3000,https://cravegenie.vercel.app").split(",")
app.add_middleware(CORSMiddleware, allow_origins=WEB_ORIGINS, allow_methods=["*"],
                   allow_headers=["Authorization", "Content-Type"], expose_headers=["Server-Timing"])
app.add_middleware(ServerTiming)


@app.exception_handler(ServiceError)
def show_service_error(request, error):
    return JSONResponse({"error": {"code": error.code, "message": error.message}}, error.status)


def current_user(login: Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]):
    user = users.user_from_token(login.credentials) if login else None
    if user is None:
        raise ServiceError("not_logged_in", "Your token is missing, wrong or expired. Log in again", 401)
    return user


CurrentUser = Annotated[dict, Depends(current_user)]


@app.get("/health")
def health():
    # Must never touch the database, so uptime pings do not use up Neon hours.
    return {"status": "ok"}


@app.get("/api/insights", response_model=Insights)
def insights():
    """The Why Engine: why dishes were left out of searches. Only totals, so it needs no login."""
    return why_engine.insights()


@app.post("/api/eval/token", response_model=Token)
def eval_token(profile: EvalProfile):
    return {"token": users.create_eval_user(profile)}


@app.post("/api/auth/signup", response_model=Token, status_code=201)
def signup(form: Signup):
    return {"token": users.signup(form)}


@app.post("/api/auth/login", response_model=Token)
def login(form: Login):
    return {"token": users.login(form)}


@app.post("/api/auth/demo", response_model=Token, status_code=201)
def demo(request: Request, regular: bool = False):
    """regular: a user with 30 days of made-up sample orders, to see what Genie learns."""
    # Render is behind Cloudflare, which writes the visitor's real address here. X-Forwarded-For can be made up.
    address = request.headers.get("cf-connecting-ip") or request.client.host
    return {"token": users.create_demo_user(address, regular)}


@app.get("/api/me", response_model=Profile)
def get_profile(user: CurrentUser):
    return wallet.in_profile(user)


@app.patch("/api/me", response_model=Profile)
def update_profile(user: CurrentUser, changes: ProfileUpdate):
    return users.update_profile(user, changes)


@app.put("/api/me/location", response_model=PlaceAnswer)
def share_location(user: CurrentUser, place: MyPlace):
    """Save the rounded location. It comes in the body, so it is in no address and no log."""
    return location.share(user, place)


@app.delete("/api/me/location", response_model=Profile)
def delete_location(user: CurrentUser):
    return wallet.in_profile(location.delete(user))


@app.get("/api/me/learned", response_model=Learned)
def what_genie_learned(user: CurrentUser):
    return learned.in_profile(user)


@app.delete("/api/me/learned/{key}", status_code=204)
def forget_learned(user: CurrentUser, key: str):
    learned.forget(user, key)


@app.post("/api/wallet/fill", response_model=Profile)
def add_demo_money(user: CurrentUser):
    """Fill the demo wallet up to its limit. This is not real money."""
    return wallet.fill(user)


@app.get("/api/home", response_model=Home)
def home_page(user: CurrentUser):
    """The best price, the best rated dishes and restaurants. With a location only near ones."""
    return home.read(user)


@app.get("/api/suggestions", response_model=Suggestions)
def suggest(user: CurrentUser):
    return suggestions.suggest(user)


@app.get("/api/restaurants", response_model=SearchResult)
def search_restaurants(user: CurrentUser, filters: Annotated[SearchFilters, Query()]):
    return catalog.search_restaurants(user, filters)


@app.get("/api/restaurants/{restaurant_id}/menu", response_model=Menu)
def get_menu(user: CurrentUser, restaurant_id: str):
    return catalog.get_menu(user, restaurant_id)


@app.get("/api/cart", response_model=Cart)
def view_cart(user: CurrentUser):
    return carts.view_cart(user)


@app.get("/api/cart/screen", response_model=CartOnScreen)
def view_cart_on_screen(user: CurrentUser):
    """The same cart for our website, with the km to the restaurant."""
    return carts.view_cart(user)


@app.post("/api/cart/items", response_model=Cart)
def add_to_cart(user: CurrentUser, request: AddToCart):
    return carts.add_to_cart(user, request)


@app.post("/api/orders/preview", response_model=Preview)
def preview_order(user: CurrentUser, request: PreviewRequest):
    return orders.preview_order(user, request)


@app.post("/api/orders", response_model=PlaceResult)
def place_order(user: CurrentUser, request: PlaceOrder):
    return orders.place_order(user, request)


@app.get("/api/orders", response_model=OrderHistory)
def past_orders(user: CurrentUser):
    return {"orders": orders.history(user)}


@app.get("/api/orders/updates")
async def follow_orders(user: CurrentUser):
    """Push every status change of the user's open orders as server-sent events, until all are finished."""
    return StreamingResponse(order_updates.stream(user), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.get("/api/orders/{order_id}", response_model=Order)
def track_order(user: CurrentUser, order_id: str):
    return orders.track_order(user, order_id)


@app.post("/api/orders/{order_id}/cancel", response_model=Order)
def cancel_order(user: CurrentUser, order_id: str):
    return orders.cancel_order(user, order_id)

@app.post("/api/chat")
async def chat(user: CurrentUser, message: ChatMessage, request: Request):
    """Stream the answer as server-sent events: text, tool_start, tool_end, cart, preview, error, done."""
    token = request.headers["authorization"].split(" ", 1)[1]
    port = request.scope["server"][1]  # the port we are running on, so the agent can call our own /mcp
    await agent.in_thread(chat_store.count_message, user)
    user = await agent.in_thread(chat_store.open_chat, user, message.chat_id)
    events = agent.start_message(user, token, port, message.message, message.dish_id, message.order_id, message.interrupted_at,
                                 message.voice)
    return StreamingResponse(events, media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.get("/api/voice/status")
def voice_status(user: CurrentUser):
    """If this is false, the website uses the browser's own voice from the first word on."""
    return {"ready": speech.is_ready(user)}


@app.post("/api/voice/hear")
async def hear(user: CurrentUser, request: Request, interrupted: bool = False):
    """Speech to text. The body is a short WAV recording. Nothing is ordered here: the text goes through /api/chat.

    interrupted: the user spoke while Genie was speaking. Then a yes does not count."""
    if int(request.headers.get("content-length", 0)) > speech.MAX_BYTES:
        raise ServiceError("too_long", "This recording is too long.", 413)
    return await speech.hear(user, await request.body(), interrupted)


@app.websocket("/api/voice/live")
async def hear_live(socket: WebSocket):
    """The same as /api/voice/hear, but the words come back while the person speaks."""
    if socket.headers.get("origin") in WEB_ORIGINS:  # a browser does not check this for us, as it does for the other routes
        await live_speech.talk(socket)
    else:
        await socket.close(1008)


@app.post("/api/voice/speak", response_class=Response)
async def speak(user: CurrentUser, words: SpeakText):
    """Text to speech, as a WAV sound."""
    return Response(await speech.speak(user, words.text), media_type="audio/mpeg")


@app.get("/api/chat", response_model=ChatHistory)
def read_chat(user: CurrentUser, chat_id: int | None = None):
    return chat_store.read_chat(chat_store.open_chat(user, chat_id))


@app.delete("/api/chat", status_code=204)
def clear_chat(user: CurrentUser):
    chat_store.clear_chat(user)


@app.get("/api/chats", response_model=ChatList)
def list_chats(user: CurrentUser):
    return chat_store.list_chats(user)


@app.post("/api/chats", response_model=NewChat)
def new_chat(user: CurrentUser):
    return chat_store.new_chat(user)


@app.delete("/api/chats/{chat_id}", status_code=204)
def delete_chat(user: CurrentUser, chat_id: int):
    chat_store.delete_chat(user, chat_id)


# Keep this last, because a mount at "/" matches every path. The MCP app itself adds /mcp.
app.mount("/", mcp_app)
