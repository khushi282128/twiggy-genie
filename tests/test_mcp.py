from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from test_commerce import auth_headers, seed_commerce_catalog

from app.models import OrderConfirmation
from app.services.commerce import _confirmation_hash


def rpc(client, headers, method, params=None, request_id=1):
    request_headers = {
        **headers,
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": "2025-03-26",
    }
    payload = {"jsonrpc": "2.0", "id": request_id, "method": method}
    if params is not None:
        payload["params"] = params
    return client.post("/mcp", headers=request_headers, json=payload)


def call_tool(client, headers, name, arguments=None):
    response = rpc(client, headers, "tools/call", {
        "name": name,
        "arguments": arguments or {},
    })
    assert response.status_code == 200
    return response.json()["result"]


def test_spa_resolution_rejects_traversal_and_symlink_escape(tmp_path):
    from app.main import resolve_frontend_file

    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("ok", encoding="utf-8")
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")

    assert resolve_frontend_file("index.html", dist) == (dist / "index.html").resolve()

    with pytest.raises(HTTPException) as traversal:
        resolve_frontend_file("../outside.txt", dist)
    assert traversal.value.status_code == 404

    link = dist / "escape.txt"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable")

    with pytest.raises(HTTPException) as escape:
        resolve_frontend_file("escape.txt", dist)
    assert escape.value.status_code == 404

    symlink_dist = tmp_path / "linked-dist"
    try:
        symlink_dist.symlink_to(dist, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("directory symlinks unavailable")
    with pytest.raises(HTTPException) as dist_escape:
        resolve_frontend_file("index.html", symlink_dist)
    assert dist_escape.value.status_code == 404


def test_mcp_auth_initialize_and_tool_schemas(client, db_session):
    seed_commerce_catalog(db_session)
    headers = auth_headers(client)
    assert rpc(client, {}, "tools/list").status_code == 401
    assert rpc(client, {"Authorization": "Bearer invalid"}, "tools/list").status_code == 401
    assert client.get("/mcp").status_code == 401
    assert client.delete("/mcp").status_code == 401
    assert client.post("/mcp/mcp").status_code == 404
    assert client.get("/mcp/mcp").status_code == 404
    assert client.post("/api/not-a-route").status_code == 404

    initialized = rpc(client, headers, "initialize", {
        "protocolVersion": "2025-03-26",
        "capabilities": {},
        "clientInfo": {"name": "integration-test", "version": "1.0"},
    })
    assert initialized.status_code == 200
    assert "result" in initialized.json()
    listed = rpc(client, headers, "tools/list")
    assert listed.status_code == 200
    tools = {item["name"]: item for item in listed.json()["result"]["tools"]}
    assert {
        "search_restaurants", "get_menu", "add_to_cart", "view_cart",
        "preview_order", "place_order", "track_order", "cancel_order",
        "update_cart_item", "remove_cart_item", "confirm_high_value_order",
    }.issubset(tools)
    for tool in tools.values():
        assert "inputSchema" in tool
        assert "outputSchema" in tool
        assert "user_id" not in tool["inputSchema"].get("properties", {})


def test_mcp_checkout_and_user_isolation(client, db_session):
    seed_commerce_catalog(db_session)
    owner = auth_headers(client, allergens=["peanuts"])
    other = auth_headers(client)

    search = call_tool(client, owner, "search_restaurants", {"city": "Bengaluru"})
    assert not search.get("isError", False)
    assert search["structuredContent"]["results"]
    menu = call_tool(client, owner, "get_menu", {"restaurant_id": "R001"})
    assert "D0002" not in {dish["id"] for dish in menu["structuredContent"]["dishes"]}
    unsafe = call_tool(client, owner, "add_to_cart", {"dish_id": "D0002", "quantity": 1})
    assert unsafe["isError"] is True
    assert "allergen" in str(unsafe["content"]).lower()

    added = call_tool(client, owner, "add_to_cart", {"dish_id": "D0001", "quantity": 1})
    assert added["structuredContent"]["total"] == 400
    assert call_tool(client, other, "view_cart")["structuredContent"]["items"] == []
    updated = call_tool(client, owner, "update_cart_item", {"dish_id": "D0001", "quantity": 2})
    assert updated["structuredContent"]["total"] == 800
    removed = call_tool(client, owner, "remove_cart_item", {"dish_id": "D0001"})
    assert removed["structuredContent"]["items"] == []
    call_tool(client, owner, "add_to_cart", {"dish_id": "D0001"})

    preview = call_tool(client, owner, "preview_order")["structuredContent"]
    confirmation_id = preview["confirmation_id"]
    foreign = call_tool(client, other, "place_order", {"confirmation_id": confirmation_id})
    assert foreign["isError"] is True
    placed = call_tool(client, owner, "place_order", {"confirmation_id": confirmation_id})
    assert placed["structuredContent"]["status"] == "PLACED"
    order_id = placed["structuredContent"]["id"]
    replay = call_tool(client, owner, "place_order", {"confirmation_id": confirmation_id})
    assert replay["isError"] is True
    assert call_tool(client, owner, "track_order", {"order_id": order_id})["structuredContent"]["id"] == order_id
    assert call_tool(client, other, "track_order", {"order_id": order_id})["isError"] is True
    assert call_tool(client, owner, "cancel_order", {"order_id": order_id})["structuredContent"]["status"] == "CANCELLED"


def test_mcp_high_value_requires_separate_approval(client, db_session):
    seed_commerce_catalog(db_session)
    headers = auth_headers(client, budget=5000)
    call_tool(client, headers, "add_to_cart", {"dish_id": "D0001", "quantity": 6})
    preview = call_tool(client, headers, "preview_order")["structuredContent"]
    assert preview["total"] == 2400
    assert preview["requires_second_confirmation"] is True
    confirmation_id = preview["confirmation_id"]
    blocked = call_tool(client, headers, "place_order", {"confirmation_id": confirmation_id})
    assert blocked["isError"] is True
    approved = call_tool(client, headers, "confirm_high_value_order", {"confirmation_id": confirmation_id})
    assert approved["structuredContent"]["confirmed"] is True
    placed = call_tool(client, headers, "place_order", {"confirmation_id": confirmation_id})
    assert placed["structuredContent"]["total"] == 2400


def test_mcp_confirmation_stale_after_edit(client, db_session):
    seed_commerce_catalog(db_session)
    headers = auth_headers(client)
    call_tool(client, headers, "add_to_cart", {"dish_id": "D0001"})
    confirmation_id = call_tool(client, headers, "preview_order")["structuredContent"]["confirmation_id"]
    call_tool(client, headers, "update_cart_item", {"dish_id": "D0001", "quantity": 2})
    stale = call_tool(client, headers, "place_order", {"confirmation_id": confirmation_id})
    assert stale["isError"] is True
    assert call_tool(client, headers, "view_cart")["structuredContent"]["total"] == 800


def test_mcp_expired_confirmation_and_no_matches(client, db_session):
    seed_commerce_catalog(db_session)
    headers = auth_headers(client)
    empty = call_tool(client, headers, "search_restaurants", {"city": "No Such City"})
    assert empty["structuredContent"]["count"] == 0
    assert empty["structuredContent"]["message"]
    call_tool(client, headers, "add_to_cart", {"dish_id": "D0001"})
    confirmation_id = call_tool(client, headers, "preview_order")["structuredContent"]["confirmation_id"]
    confirmation = db_session.get(OrderConfirmation, _confirmation_hash(confirmation_id))
    confirmation.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.commit()
    expired = call_tool(client, headers, "place_order", {"confirmation_id": confirmation_id})
    assert expired["isError"] is True
    assert "expired" in str(expired["content"]).lower()
    assert call_tool(client, headers, "view_cart")["structuredContent"]["total"] == 400