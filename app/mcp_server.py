from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from mcp.server.fastmcp import Context, FastMCP
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import Receive, Scope, Send

from app.db import get_db
from app.dependencies import get_current_user
from app.models import Profile
from app.schemas import CatalogFilters, RestaurantMenuResponse, RestaurantSearchResponse
from app.schemas_commerce import (
    CartResponse,
    ConfirmationActionResponse,
    OrderPreviewResponse,
    OrderResponse,
)
from app.services import catalog, commerce


class MCPGateway:
    def __init__(self, app: FastAPI):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        authorization = Headers(scope=scope).get("authorization", "")
        parts = authorization.split()
        if len(parts) != 2 or parts[0].lower() != "bearer":
            await JSONResponse(
                {"detail": "Invalid or missing bearer token"},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )(scope, receive, send)
            return

        provider = self.app.dependency_overrides.get(get_db, get_db)
        sessions = provider()
        try:
            db = next(sessions)
            user = get_current_user(
                HTTPAuthorizationCredentials(scheme="Bearer", credentials=parts[1]), db
            )
            user_id = user.id
        except HTTPException:
            await JSONResponse(
                {"detail": "Invalid or missing bearer token"},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )(scope, receive, send)
            return
        finally:
            sessions.close()

        scope.setdefault("state", {})["twiggy_user_id"] = user_id
        scope["state"]["twiggy_db_provider"] = provider
        await self.app.state.mcp_http(scope, receive, send)


@contextmanager
def _profile_session(ctx: Context) -> Iterator[tuple[Session, Profile]]:
    request = ctx.request_context.request
    if request is None:
        raise ValueError("Authenticated HTTP request required")
    state = request.scope.get("state", {})
    provider = state.get("twiggy_db_provider")
    user_id = state.get("twiggy_user_id")
    if provider is None or user_id is None:
        raise ValueError("Authenticated HTTP request required")
    sessions = provider()
    try:
        db = next(sessions)
        profile = db.scalar(select(Profile).where(Profile.user_id == user_id))
        if profile is None:
            raise ValueError("User profile not found")
        yield db, profile
    finally:
        sessions.close()


def _call(ctx: Context, operation: Callable):
    try:
        with _profile_session(ctx) as (db, profile):
            return operation(db, profile)
    except catalog.RestaurantNotFoundError:
        raise ValueError("Restaurant not found") from None
    except catalog.RestaurantClosedError:
        raise ValueError("Restaurant is currently closed") from None
    except commerce.CommerceError as error:
        raise ValueError(str(error)) from None
    except Exception:
        raise ValueError("Unable to complete the request") from None


def create_mcp_server() -> FastMCP:
    server = FastMCP(
        "Twiggy Genie",
        host="0.0.0.0",
        streamable_http_path="/mcp",
        stateless_http=True,
        json_response=True,
    )

    @server.tool()
    def search_restaurants(
        ctx: Context,
        city: str | None = None,
        cuisine: str | None = None,
        dish_type: Literal["veg", "egg", "nonveg"] | None = None,
        spice_level: int | None = None,
        min_spice_level: int | None = None,
        max_price: int | None = None,
        min_rating: float | None = None,
        max_delivery_eta: int | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
    ) -> RestaurantSearchResponse:
        """Search open restaurants and dishes using profile safety constraints."""
        filters = CatalogFilters(
            city=city, cuisine=cuisine, dish_type=dish_type, spice_level=spice_level,
            min_spice_level=min_spice_level, max_price=max_price, min_rating=min_rating,
            max_delivery_eta=max_delivery_eta, latitude=latitude, longitude=longitude,
        )
        return _call(ctx, lambda db, profile: catalog.search_restaurants(db, profile, filters))

    @server.tool()
    def get_menu(ctx: Context, restaurant_id: str) -> RestaurantMenuResponse:
        """Get a restaurant menu filtered by the authenticated profile."""
        return _call(
            ctx, lambda db, profile: catalog.get_restaurant_menu(
                db, profile, restaurant_id, CatalogFilters()
            )
        )

    @server.tool()
    def add_to_cart(
        ctx: Context,
        dish_id: str,
        quantity: Annotated[int, Field(ge=1, le=99)] = 1,
        max_total: Annotated[int | None, Field(gt=0)] = None,
    ) -> CartResponse:
        """Add quantity to the cart without relaxing profile or request budgets."""
        return _call(ctx, lambda db, profile: commerce.add_cart_item(
            db, profile, dish_id, quantity, max_total
        ))

    @server.tool()
    def update_cart_item(
        ctx: Context,
        dish_id: str,
        quantity: Annotated[int, Field(ge=1, le=99)],
        max_total: Annotated[int | None, Field(gt=0)] = None,
    ) -> CartResponse:
        """Set the quantity of a dish already in the cart."""
        return _call(ctx, lambda db, profile: commerce.update_cart_item(
            db, profile, dish_id, quantity, max_total
        ))

    @server.tool()
    def remove_cart_item(ctx: Context, dish_id: str) -> CartResponse:
        """Remove a dish from the cart."""
        return _call(ctx, lambda db, profile: commerce.remove_cart_item(db, profile, dish_id))

    @server.tool()
    def view_cart(ctx: Context) -> CartResponse:
        """View the authenticated user's cart."""
        return _call(ctx, lambda db, profile: commerce.get_cart(db, profile))

    @server.tool()
    def preview_order(
        ctx: Context, max_total: Annotated[int | None, Field(gt=0)] = None
    ) -> OrderPreviewResponse:
        """Preview the cart and create a five-minute confirmation ID."""
        return _call(ctx, lambda db, profile: commerce.preview_order(db, profile, max_total))

    @server.tool()
    def confirm_high_value_order(ctx: Context, confirmation_id: str) -> ConfirmationActionResponse:
        """Record separate user approval for a preview total above INR 2000."""
        return _call(ctx, lambda db, profile: commerce.confirm_high_value_order(
            db, profile, confirmation_id
        ))

    @server.tool()
    def place_order(ctx: Context, confirmation_id: str) -> OrderResponse:
        """Place an order only after explicit user approval of the preview."""
        return _call(ctx, lambda db, profile: commerce.place_order(db, profile, confirmation_id))

    @server.tool()
    def track_order(ctx: Context, order_id: str) -> OrderResponse:
        """Track an order belonging to the authenticated user."""
        return _call(ctx, lambda db, profile: commerce.get_order(db, profile, order_id))

    @server.tool()
    def cancel_order(ctx: Context, order_id: str) -> OrderResponse:
        """Cancel an eligible order belonging to the authenticated user."""
        return _call(ctx, lambda db, profile: commerce.cancel_order(db, profile, order_id))

    return server