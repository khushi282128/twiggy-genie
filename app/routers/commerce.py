from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.dependencies import get_current_user
from app.models import Profile, User
from app.schemas_commerce import (
    CancelOrderResponse,
    CartItemCommand,
    CartQuantityUpdate,
    CartResponse,
    ClearCartResponse,
    ConfirmationActionRequest,
    ConfirmationActionResponse,
    OrderPreviewResponse,
    OrderResponse,
    PlaceOrderRequest,
    PreviewOrderRequest,
)
from app.services import commerce as service
from app.services.catalog import RestaurantClosedError

router = APIRouter(tags=["cart and orders"])


def _profile(db: Session, user: User) -> Profile:
    return db.query(Profile).filter(Profile.user_id == user.id).one()


def _raise_http_error(error: Exception) -> None:
    if isinstance(error, service.CommerceError):
        raise HTTPException(status_code=error.status_code, detail=str(error)) from None
    if isinstance(error, RestaurantClosedError):
        raise HTTPException(status_code=409, detail="Restaurant is currently closed") from None
    raise error


@router.get("/api/cart", response_model=CartResponse)
def view_cart(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> CartResponse:
    return service.get_cart(db, _profile(db, user))


@router.post("/api/cart/items", response_model=CartResponse)
def add_to_cart(
    payload: CartItemCommand,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    try:
        return service.add_cart_item(
            db, _profile(db, user), payload.dish_id, payload.quantity, payload.max_total
        )
    except (service.CommerceError, RestaurantClosedError) as error:
        _raise_http_error(error)


@router.patch("/api/cart/items/{dish_id}", response_model=CartResponse)
def update_cart_quantity(
    dish_id: str,
    payload: CartQuantityUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    try:
        return service.update_cart_item(
            db, _profile(db, user), dish_id, payload.quantity, payload.max_total
        )
    except (service.CommerceError, RestaurantClosedError) as error:
        _raise_http_error(error)


@router.delete("/api/cart/items/{dish_id}", response_model=CartResponse)
def remove_from_cart(
    dish_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    try:
        return service.remove_cart_item(db, _profile(db, user), dish_id)
    except service.CommerceError as error:
        _raise_http_error(error)


@router.delete("/api/cart", response_model=ClearCartResponse)
def empty_cart(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> ClearCartResponse:
    return service.clear_cart(db, _profile(db, user))


@router.post("/api/orders/preview", response_model=OrderPreviewResponse)
def preview_order(
    payload: PreviewOrderRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderPreviewResponse:
    try:
        return service.preview_order(db, _profile(db, user), payload.max_total)
    except (service.CommerceError, RestaurantClosedError) as error:
        _raise_http_error(error)


@router.post("/api/orders/confirm-high-value", response_model=ConfirmationActionResponse)
def confirm_high_value(
    payload: ConfirmationActionRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConfirmationActionResponse:
    try:
        return service.confirm_high_value_order(
            db, _profile(db, user), payload.confirmation_id
        )
    except (service.CommerceError, RestaurantClosedError) as error:
        _raise_http_error(error)


@router.post("/api/orders", response_model=OrderResponse, status_code=201)
def place_order(
    payload: PlaceOrderRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderResponse:
    try:
        return service.place_order(db, _profile(db, user), payload.confirmation_id)
    except (service.CommerceError, RestaurantClosedError) as error:
        _raise_http_error(error)


@router.get("/api/orders/{order_id}", response_model=OrderResponse)
def track_order(
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderResponse:
    try:
        return service.get_order(db, _profile(db, user), order_id)
    except service.CommerceError as error:
        _raise_http_error(error)


@router.post("/api/orders/{order_id}/cancel", response_model=CancelOrderResponse)
def cancel_order(
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CancelOrderResponse:
    try:
        order = service.cancel_order(db, _profile(db, user), order_id)
    except service.CommerceError as error:
        _raise_http_error(error)
    return CancelOrderResponse(order=order, message="Order cancelled")