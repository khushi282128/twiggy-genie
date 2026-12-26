from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy import select

from app.models import Cart, CartItem, Dish, Order, OrderConfirmation, Restaurant
from app.services.commerce import _cart_statement, _confirmation_hash


def test_cart_lock_sql_only_locks_base_cart_row():
    statement = _cart_statement("user-id", lock=True)
    sql = str(statement.compile(dialect=postgresql.dialect())).upper()

    assert "FOR UPDATE OF CARTS" in sql
    assert " JOIN " not in sql


def seed_commerce_catalog(db):
    open_restaurant = Restaurant(
        id="R001",
        name="Open Kitchen",
        city="Bengaluru",
        cuisine="South Indian",
        description="Catalogue text only",
        lat=13.0,
        lng=77.0,
        rating=4.8,
        open_hours="10:00-23:00",
        is_open=True,
        price_band=2,
    )
    second_restaurant = Restaurant(
        id="R002",
        name="Second Kitchen",
        city="Bengaluru",
        cuisine="North Indian",
        description="Catalogue text only",
        lat=13.1,
        lng=77.1,
        rating=4.3,
        open_hours="10:00-23:00",
        is_open=True,
        price_band=2,
    )
    closed_restaurant = Restaurant(
        id="R003",
        name="Closed Kitchen",
        city="Bengaluru",
        cuisine="Biryani",
        description="Catalogue text only",
        lat=13.2,
        lng=77.2,
        rating=4.1,
        open_hours="10:00-23:00",
        is_open=False,
        price_band=2,
    )
    open_restaurant.dishes = [
        Dish(
            id="D0001",
            name="Jain Veg Meal",
            veg_type="veg",
            jain_friendly=True,
            spice_level=2,
            allergens=[],
            price=400,
            prep_minutes=10,
            rating=4.5,
        ),
        Dish(
            id="D0002",
            name="Regular Veg Meal",
            veg_type="veg",
            jain_friendly=False,
            spice_level=3,
            allergens=["ground nut"],
            price=200,
            prep_minutes=12,
            rating=4.0,
        ),
        Dish(
            id="D0003",
            name="Egg Meal",
            veg_type="egg",
            jain_friendly=False,
            spice_level=2,
            allergens=["egg"],
            price=300,
            prep_minutes=12,
            rating=4.2,
        ),
        Dish(
            id="D0004",
            name="Chicken Meal",
            veg_type="nonveg",
            jain_friendly=False,
            spice_level=4,
            allergens=["peanut"],
            price=500,
            prep_minutes=18,
            rating=4.6,
        ),
    ]
    second_restaurant.dishes = [
        Dish(
            id="D0005",
            name="Second Restaurant Meal",
            veg_type="veg",
            jain_friendly=True,
            spice_level=1,
            allergens=[],
            price=250,
            prep_minutes=8,
            rating=4.1,
        )
    ]
    closed_restaurant.dishes = [
        Dish(
            id="D0006",
            name="Closed Restaurant Meal",
            veg_type="veg",
            jain_friendly=True,
            spice_level=1,
            allergens=[],
            price=250,
            prep_minutes=8,
            rating=4.1,
        )
    ]
    db.add_all([open_restaurant, second_restaurant, closed_restaurant])
    db.commit()


def auth_headers(client, diet="veg", allergens=None, budget=1500):
    response = client.post(
        "/api/eval/token",
        json={
            "diet": diet,
            "allergens": allergens or [],
            "city": "Bengaluru",
            "budget": budget,
        },
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['token']}"}


def add_item(client, headers, dish_id="D0001", quantity=1, max_total=None):
    payload = {"dish_id": dish_id, "quantity": quantity}
    if max_total is not None:
        payload["max_total"] = max_total
    return client.post("/api/cart/items", headers=headers, json=payload)


def test_cart_rejects_diet_allergen_closed_and_multi_restaurant(client, db_session):
    seed_commerce_catalog(db_session)
    veg_user = auth_headers(client, allergens=["PEANUTS"])

    unsafe_diet = add_item(client, veg_user, "D0004")
    unsafe_allergen = add_item(client, veg_user, "D0002")
    closed_restaurant = add_item(client, veg_user, "D0006")
    assert unsafe_diet.status_code == 422
    assert unsafe_allergen.status_code == 422
    assert closed_restaurant.status_code == 409
    assert client.get("/api/cart", headers=veg_user).json()["items"] == []

    first_add = add_item(client, veg_user, "D0001")
    assert first_add.status_code == 200
    second_restaurant = add_item(client, veg_user, "D0005")
    assert second_restaurant.status_code == 409
    cart = client.get("/api/cart", headers=veg_user).json()
    assert [item["dish_id"] for item in cart["items"]] == ["D0001"]

    jain_user = auth_headers(client, diet="jain")
    non_jain_dish = add_item(client, jain_user, "D0002")
    assert non_jain_dish.status_code == 422

    egg_user = auth_headers(client, diet="eggetarian")
    allowed_egg = add_item(client, egg_user, "D0003")
    assert allowed_egg.status_code == 200


def test_budget_rejection_does_not_change_cart_and_clear_resets(client, db_session):
    seed_commerce_catalog(db_session)
    headers = auth_headers(client, budget=500)
    added = add_item(client, headers, "D0001")
    before = added.json()
    over_budget = add_item(client, headers, "D0001", quantity=1, max_total=700)

    assert added.status_code == 200
    assert over_budget.status_code == 409
    after = client.get("/api/cart", headers=headers).json()
    assert after["version"] == before["version"]
    assert after["total"] == 400
    assert len(after["items"]) == 1

    lower_request_budget = client.patch(
        "/api/cart/items/D0001",
        headers=headers,
        json={"quantity": 2, "max_total": 700},
    )
    assert lower_request_budget.status_code == 409
    assert client.get("/api/cart", headers=headers).json()["total"] == 400

    cleared = client.delete("/api/cart", headers=headers)
    assert cleared.status_code == 200
    assert cleared.json()["cleared"] is True
    cart = client.get("/api/cart", headers=headers).json()
    assert cart["total"] == 0
    assert cart["restaurant_id"] is None
    assert cart["request_budget"] is None


def test_user_cart_and_order_isolation(client, db_session):
    seed_commerce_catalog(db_session)
    first_user = auth_headers(client)
    second_user = auth_headers(client)
    assert add_item(client, first_user).status_code == 200
    assert client.get("/api/cart", headers=second_user).json()["items"] == []

    preview = client.post("/api/orders/preview", headers=first_user, json={})
    confirmation_id = preview.json()["confirmation_id"]
    placed = client.post(
        "/api/orders", headers=first_user, json={"confirmation_id": confirmation_id}
    )
    assert placed.status_code == 201
    assert client.get(
        f"/api/orders/{placed.json()['id']}", headers=second_user
    ).status_code == 404
    assert client.get("/api/cart", headers=first_user).json()["items"] == []


def test_confirmation_is_required_single_use_and_stale_after_cart_edit(client, db_session):
    seed_commerce_catalog(db_session)
    headers = auth_headers(client)
    no_confirmation = client.post("/api/orders", headers=headers, json={"confirmation_id": "x" * 32})
    assert no_confirmation.status_code == 409

    add_item(client, headers)
    preview = client.post("/api/orders/preview", headers=headers, json={})
    token = preview.json()["confirmation_id"]
    assert preview.json()["total"] == 400
    assert preview.json()["estimated_eta_minutes"] >= 10

    updated = client.patch(
        "/api/cart/items/D0001", headers=headers, json={"quantity": 2}
    )
    assert updated.status_code == 200
    stale = client.post("/api/orders", headers=headers, json={"confirmation_id": token})
    assert stale.status_code == 409
    assert client.get("/api/cart", headers=headers).json()["total"] == 800

    fresh_preview = client.post("/api/orders/preview", headers=headers, json={})
    fresh_token = fresh_preview.json()["confirmation_id"]
    placed = client.post(
        "/api/orders", headers=headers, json={"confirmation_id": fresh_token}
    )
    assert placed.status_code == 201
    replay = client.post(
        "/api/orders", headers=headers, json={"confirmation_id": fresh_token}
    )
    assert replay.status_code == 409


def test_expired_and_other_user_confirmations_are_rejected(client, db_session):
    seed_commerce_catalog(db_session)
    owner = auth_headers(client)
    other_user = auth_headers(client)
    add_item(client, owner)
    preview = client.post("/api/orders/preview", headers=owner, json={})
    confirmation_id = preview.json()["confirmation_id"]

    foreign_use = client.post(
        "/api/orders", headers=other_user, json={"confirmation_id": confirmation_id}
    )
    assert foreign_use.status_code == 409

    confirmation = db_session.get(OrderConfirmation, _confirmation_hash(confirmation_id))
    confirmation.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.commit()
    expired = client.post(
        "/api/orders", headers=owner, json={"confirmation_id": confirmation_id}
    )
    assert expired.status_code == 409
    assert client.get("/api/cart", headers=owner).json()["total"] == 400


def test_high_value_order_needs_separate_confirmation(client, db_session):
    seed_commerce_catalog(db_session)
    headers = auth_headers(client, budget=5000)
    assert add_item(client, headers, quantity=6).status_code == 200
    preview = client.post("/api/orders/preview", headers=headers, json={})
    assert preview.status_code == 200
    assert preview.json()["total"] == 2400
    assert preview.json()["requires_second_confirmation"] is True

    token = preview.json()["confirmation_id"]
    blocked = client.post("/api/orders", headers=headers, json={"confirmation_id": token})
    assert blocked.status_code == 409
    assert client.get("/api/cart", headers=headers).json()["total"] == 2400

    confirmed = client.post(
        "/api/orders/confirm-high-value",
        headers=headers,
        json={"confirmation_id": token},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["confirmed"] is True
    placed = client.post("/api/orders", headers=headers, json={"confirmation_id": token})
    assert placed.status_code == 201
    assert placed.json()["total"] == 2400


def test_persisted_lifecycle_transitions_and_cancellation(client, db_session, monkeypatch):
    seed_commerce_catalog(db_session)
    headers = auth_headers(client)
    from app.services import commerce

    base_time = datetime(2026, 12, 22, 10, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(commerce, "_now", lambda: base_time)
    add_item(client, headers)
    token = client.post("/api/orders/preview", headers=headers, json={}).json()["confirmation_id"]

    placed = client.post("/api/orders", headers=headers, json={"confirmation_id": token})
    assert placed.status_code == 201
    order_id = placed.json()["id"]
    assert placed.json()["status"] == "PLACED"

    for elapsed, expected in (
        (2, "ACCEPTED"),
        (5, "PREPARING"),
        (10, "OUT_FOR_DELIVERY"),
        (21, "DELIVERED"),
    ):
        monkeypatch.setattr(
            commerce,
            "_now",
            lambda minutes=elapsed: base_time + timedelta(minutes=minutes),
        )
        tracked = client.get(f"/api/orders/{order_id}", headers=headers)
        assert tracked.status_code == 200
        assert tracked.json()["status"] == expected

    persisted = db_session.scalar(select(Order).where(Order.id == order_id))
    assert persisted.accepted_at is not None
    assert persisted.preparing_at is not None
    assert persisted.out_for_delivery_at is not None
    assert persisted.delivered_at is not None
    cannot_cancel = client.post(f"/api/orders/{order_id}/cancel", headers=headers)
    assert cannot_cancel.status_code == 409

    monkeypatch.setattr(commerce, "_now", lambda: base_time)
    cancel_user = auth_headers(client)
    add_item(client, cancel_user)
    cancel_token = client.post(
        "/api/orders/preview", headers=cancel_user, json={}
    ).json()["confirmation_id"]
    cancel_placed = client.post(
        "/api/orders", headers=cancel_user, json={"confirmation_id": cancel_token}
    )
    cancelled = client.post(
        f"/api/orders/{cancel_placed.json()['id']}/cancel", headers=cancel_user
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["order"]["status"] == "CANCELLED"