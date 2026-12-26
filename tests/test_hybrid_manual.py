from test_commerce import auth_headers, seed_commerce_catalog
from test_mcp import call_tool


def test_manual_browsing_and_shared_mcp_cart(client, db_session):
    seed_commerce_catalog(db_session)
    headers = auth_headers(client, diet="veg", allergens=["peanuts"], budget=1500)

    search = client.get(
        "/api/restaurants/search",
        headers=headers,
        params={"city": "Bengaluru", "cuisine": "South Indian", "dish_type": "veg", "max_price": 500, "min_rating": 4},
    )
    assert search.status_code == 200
    restaurant = search.json()["results"][0]
    assert restaurant["id"] == "R001"
    assert "D0002" not in {dish["id"] for dish in restaurant["dishes"]}
    menu = client.get("/api/restaurants/R001/menu", headers=headers)
    assert menu.status_code == 200
    assert "D0001" in {dish["id"] for dish in menu.json()["dishes"]}
    assert "D0002" not in {dish["id"] for dish in menu.json()["dishes"]}

    unsafe = client.post("/api/cart/items", headers=headers, json={"dish_id": "D0002", "quantity": 1})
    assert unsafe.status_code == 422
    assert client.get("/api/cart", headers=headers).json()["items"] == []

    added = client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1})
    assert added.status_code == 200
    assert call_tool(client, headers, "view_cart")["structuredContent"]["total"] == 400
    changed = call_tool(client, headers, "update_cart_item", {"dish_id": "D0001", "quantity": 2})
    assert changed["structuredContent"]["total"] == 800
    assert client.get("/api/cart", headers=headers).json()["total"] == 800

    preview = client.post("/api/orders/preview", headers=headers, json={})
    assert preview.status_code == 200
    first_confirmation = preview.json()["confirmation_id"]
    assert client.patch("/api/cart/items/D0001", headers=headers, json={"quantity": 1}).status_code == 200
    assert client.post("/api/orders", headers=headers, json={"confirmation_id": first_confirmation}).status_code == 409

    confirmation = client.post("/api/orders/preview", headers=headers, json={}).json()["confirmation_id"]
    placed = client.post("/api/orders", headers=headers, json={"confirmation_id": confirmation})
    assert placed.status_code == 201
    order_id = placed.json()["id"]
    assert placed.json()["status"] == "PLACED"
    assert call_tool(client, headers, "view_cart")["structuredContent"]["items"] == []
    tracked = client.get(f"/api/orders/{order_id}", headers=headers)
    assert tracked.status_code == 200
    assert tracked.json()["id"] == order_id
    assert client.post(f"/api/orders/{order_id}/cancel", headers=headers).json()["order"]["status"] == "CANCELLED"


def test_manual_high_value_checkout_requires_separate_approval(client, db_session):
    seed_commerce_catalog(db_session)
    headers = auth_headers(client, budget=5000)
    assert client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 6}).status_code == 200
    preview = client.post("/api/orders/preview", headers=headers, json={}).json()
    assert preview["total"] == 2400
    assert preview["requires_second_confirmation"] is True
    confirmation = {"confirmation_id": preview["confirmation_id"]}
    assert client.post("/api/orders", headers=headers, json=confirmation).status_code == 409
    assert client.post("/api/orders/confirm-high-value", headers=headers, json=confirmation).status_code == 200
    placed = client.post("/api/orders", headers=headers, json=confirmation)
    assert placed.status_code == 201
    assert placed.json()["status"] == "PLACED"