"""HTTP routes. They only pass requests to the service functions; every rule lives there."""
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Query
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app import carts, catalog, orders, users
from app.db import close_pool
from app.errors import ServiceError
from app.mcp_server import create_mcp_app, mcp
from app.models import (AddToCart, Cart, EvalProfile, Login, Menu, Order, PlaceOrder, PlaceResult, Preview,
                        PreviewRequest, Profile, ProfileUpdate, SearchFilters, SearchResult, Signup, Token)


mcp_app = create_mcp_app()


@asynccontextmanager
async def lifespan(app):
    # A mounted app cannot start itself, so the MCP session manager is started here.
    async with mcp.session_manager.run():
        yield
    close_pool()


app = FastAPI(title="CraveGenie, the AI ordering assistant for Twiggy", lifespan=lifespan)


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


@app.post("/api/eval/token", response_model=Token)
def eval_token(profile: EvalProfile):
    return {"token": users.create_eval_user(profile)}


@app.post("/api/auth/signup", response_model=Token, status_code=201)
def signup(form: Signup):
    return {"token": users.signup(form)}


@app.post("/api/auth/login", response_model=Token)
def login(form: Login):
    return {"token": users.login(form)}


@app.get("/api/me", response_model=Profile)
def get_profile(user: CurrentUser):
    return user


@app.patch("/api/me", response_model=Profile)
def update_profile(user: CurrentUser, changes: ProfileUpdate):
    return users.update_profile(user, changes)


@app.get("/api/restaurants", response_model=SearchResult)
def search_restaurants(user: CurrentUser, filters: Annotated[SearchFilters, Query()]):
    return catalog.search_restaurants(user, filters)


@app.get("/api/restaurants/{restaurant_id}/menu", response_model=Menu)
def get_menu(user: CurrentUser, restaurant_id: str):
    return catalog.get_menu(user, restaurant_id)


@app.get("/api/cart", response_model=Cart)
def view_cart(user: CurrentUser):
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


@app.get("/api/orders/{order_id}", response_model=Order)
def track_order(user: CurrentUser, order_id: str):
    return orders.track_order(user, order_id)


@app.post("/api/orders/{order_id}/cancel", response_model=Order)
def cancel_order(user: CurrentUser, order_id: str):
    return orders.cancel_order(user, order_id)


# Keep this last, because a mount at "/" matches every path. The MCP app itself adds /mcp.
app.mount("/", mcp_app)
