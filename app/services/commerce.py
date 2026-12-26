import hashlib
import json
import math
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models import (
    Cart,
    CartItem,
    Dish,
    Order,
    OrderConfirmation,
    OrderItem,
    Profile,
    Restaurant,
)
from app.schemas import CatalogFilters
from app.schemas_commerce import (
    CartItemResponse,
    CartResponse,
    ClearCartResponse,
    ConfirmationActionResponse,
    OrderItemResponse,
    OrderPreviewResponse,
    OrderResponse,
)
from app.services.catalog import (
    RestaurantClosedError,
    dish_allowed_for_profile,
    get_restaurant_menu,
    _location_for_search,
    _dish_result,
)

CONFIRMATION_TTL = timedelta(minutes=5)
HIGH_VALUE_LIMIT = 2000
ORDER_STAGE_MINUTES = {
    "ACCEPTED": 1,
    "PREPARING": 3,
    "OUT_FOR_DELIVERY": 8,
    "DELIVERED": 20,
}


class CommerceError(Exception):
    status_code = 409


class CommerceNotFound(CommerceError):
    status_code = 404


class CommerceInvalid(CommerceError):
    status_code = 422


class CommerceConflict(CommerceError):
    status_code = 409


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def _confirmation_hash(confirmation_id: str) -> str:
    return hashlib.sha256(confirmation_id.encode("utf-8")).hexdigest()


def _cart_statement(user_id: str, *, lock: bool = False):
    statement = (
        select(Cart)
        .where(Cart.user_id == user_id)
        .options(
            selectinload(Cart.items)
            .joinedload(CartItem.dish)
            .joinedload(Dish.restaurant),
            selectinload(Cart.restaurant),
        )
    )
    if lock:
        statement = statement.with_for_update(of=Cart)
    return statement


def _load_cart(db: Session, user_id: str, *, lock: bool = False) -> Cart | None:
    return db.scalar(_cart_statement(user_id, lock=lock))


def _invalidate_confirmations(db: Session, cart_id: str, now: datetime) -> None:
    db.execute(
        update(OrderConfirmation)
        .where(
            OrderConfirmation.cart_id == cart_id,
            OrderConfirmation.consumed_at.is_(None),
            OrderConfirmation.invalidated_at.is_(None),
        )
        .values(invalidated_at=now)
    )


def _touch_cart(db: Session, cart: Cart, now: datetime) -> None:
    if cart.id is not None:
        _invalidate_confirmations(db, cart.id, now)
    cart.version += 1
    cart.updated_at = now


def _cart_total(cart: Cart) -> int:
    return sum(item.dish.price * item.quantity for item in cart.items)


def _effective_budget(profile: Profile, cart: Cart, requested_budget: int | None = None) -> int:
    limits = [profile.default_budget]
    if cart.request_budget is not None:
        limits.append(cart.request_budget)
    if requested_budget is not None:
        limits.append(requested_budget)
    return min(limits)


def _cart_item_response(db: Session, item: CartItem) -> CartItemResponse:
    origin = _location_for_search(db, item.dish.restaurant, CatalogFilters())
    dish = _dish_result(item.dish, item.dish.restaurant, origin)
    return CartItemResponse(
        dish_id=item.dish_id,
        name=item.dish.name,
        quantity=item.quantity,
        unit_price=item.dish.price,
        line_total=item.dish.price * item.quantity,
        dish=dish,
    )


def _cart_response(db: Session, profile: Profile, cart: Cart) -> CartResponse:
    return CartResponse(
        id=cart.id,
        restaurant_id=cart.restaurant_id,
        version=cart.version,
        budget_limit=_effective_budget(profile, cart),
        request_budget=cart.request_budget,
        total=_cart_total(cart),
        items=[_cart_item_response(db, item) for item in cart.items],
    )


def _check_dish(profile: Profile, dish: Dish) -> None:
    if not dish.restaurant.is_open:
        raise RestaurantClosedError(dish.restaurant_id)
    if not dish_allowed_for_profile(profile, dish):
        raise CommerceInvalid("Dish conflicts with the user's diet or allergen profile")


def _validate_cart(db: Session, profile: Profile, cart: Cart) -> tuple[int, Restaurant]:
    if not cart.items or cart.restaurant_id is None:
        raise CommerceConflict("Cart is empty")
    restaurant = cart.restaurant or cart.items[0].dish.restaurant
    if not restaurant.is_open:
        raise RestaurantClosedError(restaurant.id)
    total = 0
    for item in cart.items:
        _check_dish(profile, item.dish)
        if item.dish.restaurant_id != cart.restaurant_id:
            raise CommerceConflict("Cart items must belong to one restaurant")
        if item.quantity < 1 or item.quantity > 99:
            raise CommerceInvalid("Quantity must be between 1 and 99")
        total += item.dish.price * item.quantity
    if total > _effective_budget(profile, cart):
        raise CommerceConflict("Cart total exceeds the active budget limit")
    return total, restaurant


def get_cart(db: Session, profile: Profile) -> CartResponse:
    cart = _load_cart(db, profile.user_id)
    if cart is None:
        cart = Cart(user_id=profile.user_id)
        db.add(cart)
        db.commit()
        db.refresh(cart)
        cart = _load_cart(db, profile.user_id)
    return _cart_response(db, profile, cart)


def add_cart_item(
    db: Session,
    profile: Profile,
    dish_id: str,
    quantity: int,
    max_total: int | None = None,
) -> CartResponse:
    dish = db.scalar(
        select(Dish).where(Dish.id == dish_id).options(joinedload(Dish.restaurant))
    )
    if dish is None:
        raise CommerceNotFound("Dish not found")
    _check_dish(profile, dish)

    cart = _load_cart(db, profile.user_id, lock=True)
    if cart is None:
        cart = Cart(user_id=profile.user_id)
    if cart.items and cart.restaurant_id != dish.restaurant_id:
        raise CommerceConflict("A cart can contain dishes from one restaurant only")

    existing = next((item for item in cart.items if item.dish_id == dish_id), None)
    next_quantity = quantity + (existing.quantity if existing is not None else 0)
    if next_quantity > 99:
        raise CommerceInvalid("Combined quantity cannot exceed 99")
    next_budget = _effective_budget(profile, cart, max_total)
    proposed_total = _cart_total(cart) + dish.price * quantity
    if proposed_total > next_budget:
        raise CommerceConflict("Adding this dish would exceed the active budget limit")

    now = _now()
    if cart.id is None:
        db.add(cart)
        db.flush()
    _touch_cart(db, cart, now)
    cart.restaurant_id = dish.restaurant_id
    if max_total is not None:
        cart.request_budget = min(cart.request_budget or max_total, max_total)
    if existing is None:
        cart.items.append(CartItem(dish_id=dish_id, quantity=quantity, dish=dish))
    else:
        existing.quantity = next_quantity
    db.commit()
    cart = _load_cart(db, profile.user_id)
    return _cart_response(db, profile, cart)


def update_cart_item(
    db: Session,
    profile: Profile,
    dish_id: str,
    quantity: int,
    max_total: int | None = None,
) -> CartResponse:
    cart = _load_cart(db, profile.user_id, lock=True)
    if cart is None:
        raise CommerceNotFound("Cart not found")
    item = next((entry for entry in cart.items if entry.dish_id == dish_id), None)
    if item is None:
        raise CommerceNotFound("Cart item not found")
    _check_dish(profile, item.dish)
    next_budget = _effective_budget(profile, cart, max_total)
    proposed_total = sum(
        entry.dish.price * (quantity if entry.dish_id == dish_id else entry.quantity)
        for entry in cart.items
    )
    if proposed_total > next_budget:
        raise CommerceConflict("Updating this quantity would exceed the active budget limit")

    now = _now()
    _touch_cart(db, cart, now)
    item.quantity = quantity
    if max_total is not None:
        cart.request_budget = min(cart.request_budget or max_total, max_total)
    db.commit()
    cart = _load_cart(db, profile.user_id)
    return _cart_response(db, profile, cart)


def remove_cart_item(db: Session, profile: Profile, dish_id: str) -> CartResponse:
    cart = _load_cart(db, profile.user_id, lock=True)
    if cart is None:
        raise CommerceNotFound("Cart not found")
    item = next((entry for entry in cart.items if entry.dish_id == dish_id), None)
    if item is None:
        raise CommerceNotFound("Cart item not found")
    now = _now()
    _touch_cart(db, cart, now)
    cart.items.remove(item)
    if not cart.items:
        cart.restaurant_id = None
        cart.request_budget = None
    db.commit()
    cart = _load_cart(db, profile.user_id)
    return _cart_response(db, profile, cart)


def clear_cart(db: Session, profile: Profile) -> ClearCartResponse:
    cart = _load_cart(db, profile.user_id, lock=True)
    if cart is None:
        cart = Cart(user_id=profile.user_id)
        db.add(cart)
        db.flush()
    now = _now()
    _touch_cart(db, cart, now)
    cart.items.clear()
    cart.restaurant_id = None
    cart.request_budget = None
    db.commit()
    return ClearCartResponse(cleared=True, version=cart.version)


def _snapshot_hash(cart: Cart) -> str:
    snapshot = [
        {"dish_id": item.dish_id, "quantity": item.quantity, "unit_price": item.dish.price}
        for item in sorted(cart.items, key=lambda entry: entry.dish_id)
    ]
    encoded = json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _estimated_cart_eta(db: Session, cart: Cart) -> int:
    restaurant = cart.restaurant or cart.items[0].dish.restaurant
    origin = _location_for_search(db, restaurant, CatalogFilters())
    return max(
        _dish_result(item.dish, restaurant, origin).delivery_eta_minutes
        for item in cart.items
    )


def preview_order(
    db: Session,
    profile: Profile,
    max_total: int | None = None,
) -> OrderPreviewResponse:
    cart = _load_cart(db, profile.user_id, lock=True)
    if cart is None:
        raise CommerceConflict("Cart is empty")
    total, restaurant = _validate_cart(db, profile, cart)
    next_budget = _effective_budget(profile, cart, max_total)
    if total > next_budget:
        raise CommerceConflict("Cart total exceeds the requested budget")

    now = _now()
    if max_total is not None and (cart.request_budget is None or max_total < cart.request_budget):
        _touch_cart(db, cart, now)
        cart.request_budget = max_total

    confirmation_id = secrets.token_urlsafe(32)
    expires_at = now + CONFIRMATION_TTL
    confirmation = OrderConfirmation(
        confirmation_hash=_confirmation_hash(confirmation_id),
        user_id=profile.user_id,
        cart_id=cart.id,
        cart_version=cart.version,
        snapshot_hash=_snapshot_hash(cart),
        total=total,
        expires_at=expires_at,
    )
    db.add(confirmation)
    db.commit()
    cart = _load_cart(db, profile.user_id)
    return OrderPreviewResponse(
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        items=[_cart_item_response(db, item) for item in cart.items],
        total=total,
        estimated_eta_minutes=_estimated_cart_eta(db, cart),
        confirmation_id=confirmation_id,
        expires_at=expires_at,
        requires_second_confirmation=total > HIGH_VALUE_LIMIT,
    )


def _get_valid_confirmation(
    db: Session,
    profile: Profile,
    confirmation_id: str,
    *,
    lock: bool = False,
) -> OrderConfirmation:
    statement = select(OrderConfirmation).where(
        OrderConfirmation.confirmation_hash == _confirmation_hash(confirmation_id),
        OrderConfirmation.user_id == profile.user_id,
    )
    if lock:
        statement = statement.with_for_update()
    confirmation = db.scalar(statement)
    now = _now()
    if (
        confirmation is None
        or confirmation.consumed_at is not None
        or confirmation.invalidated_at is not None
        or _utc(confirmation.expires_at) <= now
    ):
        raise CommerceConflict("Confirmation is invalid, expired, stale, or already used")
    return confirmation


def confirm_high_value_order(
    db: Session,
    profile: Profile,
    confirmation_id: str,
) -> ConfirmationActionResponse:
    confirmation = _get_valid_confirmation(db, profile, confirmation_id, lock=True)
    if confirmation.total <= HIGH_VALUE_LIMIT:
        raise CommerceInvalid("Separate confirmation is only required above INR 2000")
    cart = _load_cart(db, profile.user_id, lock=True)
    if cart is None or cart.id != confirmation.cart_id or cart.version != confirmation.cart_version:
        raise CommerceConflict("Cart changed after this order was previewed")
    _validate_cart(db, profile, cart)
    if _snapshot_hash(cart) != confirmation.snapshot_hash:
        raise CommerceConflict("Cart contents or prices changed after preview")
    confirmation.high_value_confirmed_at = _now()
    db.commit()
    return ConfirmationActionResponse(confirmed=True, expires_at=confirmation.expires_at)


def _order_response(db: Session, order: Order) -> OrderResponse:
    restaurant = order.restaurant
    items = [
        OrderItemResponse(
            dish_id=item.dish_id,
            dish_name=item.dish_name,
            quantity=item.quantity,
            unit_price=item.unit_price,
            line_total=item.unit_price * item.quantity,
        )
        for item in order.items
    ]
    # Keep ETA tied to the persisted item and current catalogue prep estimate.
    dishes = [db.get(Dish, item.dish_id) for item in order.items]
    origin = _location_for_search(db, restaurant, CatalogFilters())
    eta = max(
        (_dish_result(dish, restaurant, origin).delivery_eta_minutes for dish in dishes if dish),
        default=0,
    )
    return OrderResponse(
        id=order.id,
        restaurant_id=order.restaurant_id,
        restaurant_name=restaurant.name,
        total=order.total,
        status=order.status,
        placed_at=order.placed_at,
        accepted_at=order.accepted_at,
        preparing_at=order.preparing_at,
        out_for_delivery_at=order.out_for_delivery_at,
        delivered_at=order.delivered_at,
        cancelled_at=order.cancelled_at,
        estimated_eta_minutes=eta,
        items=items,
    )


def place_order(db: Session, profile: Profile, confirmation_id: str) -> OrderResponse:
    confirmation = _get_valid_confirmation(db, profile, confirmation_id, lock=True)
    cart = _load_cart(db, profile.user_id, lock=True)
    if cart is None or cart.id != confirmation.cart_id or cart.version != confirmation.cart_version:
        raise CommerceConflict("Cart changed after this order was previewed")
    total, restaurant = _validate_cart(db, profile, cart)
    if (
        _snapshot_hash(cart) != confirmation.snapshot_hash
        or total != confirmation.total
    ):
        raise CommerceConflict("Cart contents or prices changed after preview")
    if total > HIGH_VALUE_LIMIT and confirmation.high_value_confirmed_at is None:
        raise CommerceConflict("A separate high-value confirmation is required")

    now = _now()
    order = Order(
        user_id=profile.user_id,
        restaurant_id=restaurant.id,
        total=total,
        status="PLACED",
        placed_at=now,
        items=[
            OrderItem(
                dish_id=item.dish_id,
                dish_name=item.dish.name,
                unit_price=item.dish.price,
                quantity=item.quantity,
            )
            for item in cart.items
        ],
    )
    confirmation.consumed_at = now
    _touch_cart(db, cart, now)
    cart.items.clear()
    cart.restaurant_id = None
    cart.request_budget = None
    db.add(order)
    db.commit()
    return _order_response(db, order)


def _advance_lifecycle(order: Order, now: datetime) -> bool:
    if order.status in {"CANCELLED", "DELIVERED"}:
        return False
    placed_at = _utc(order.placed_at)
    milestones = (
        ("ACCEPTED", "accepted_at"),
        ("PREPARING", "preparing_at"),
        ("OUT_FOR_DELIVERY", "out_for_delivery_at"),
        ("DELIVERED", "delivered_at"),
    )
    status_order = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    current_index = status_order.index(order.status)
    changed = False
    for status_value, timestamp_field in milestones:
        milestone_at = placed_at + timedelta(minutes=ORDER_STAGE_MINUTES[status_value])
        if now >= milestone_at and current_index < status_order.index(status_value):
            setattr(order, timestamp_field, milestone_at)
            order.status = status_value
            current_index = status_order.index(status_value)
            changed = True
    return changed


def get_order(db: Session, profile: Profile, order_id: str) -> OrderResponse:
    order = db.scalar(
        select(Order)
        .where(Order.id == order_id, Order.user_id == profile.user_id)
        .options(selectinload(Order.items), joinedload(Order.restaurant))
        .with_for_update(of=Order)
    )
    if order is None:
        raise CommerceNotFound("Order not found")
    if _advance_lifecycle(order, _now()):
        db.commit()
        db.refresh(order)
    return _order_response(db, order)


def cancel_order(db: Session, profile: Profile, order_id: str) -> OrderResponse:
    order = db.scalar(
        select(Order)
        .where(Order.id == order_id, Order.user_id == profile.user_id)
        .options(selectinload(Order.items), joinedload(Order.restaurant))
        .with_for_update(of=Order)
    )
    if order is None:
        raise CommerceNotFound("Order not found")
    _advance_lifecycle(order, _now())
    if order.status not in {"PLACED", "ACCEPTED", "PREPARING"}:
        raise CommerceConflict("Order can no longer be cancelled")
    order.status = "CANCELLED"
    order.cancelled_at = _now()
    db.commit()
    return _order_response(db, order)