def test_eval_token_contract_creates_fresh_user(client):
    profile = {
        "diet": "eggetarian",
        "allergens": ["peanut"],
        "city": "Mumbai",
        "budget": 500,
    }
    first = client.post("/api/eval/token", json=profile)
    second = client.post("/api/eval/token", json=profile)

    assert first.status_code == 200
    assert list(first.json()) == ["token"]
    assert second.status_code == 200
    assert first.json()["token"] != second.json()["token"]

    headers = {"Authorization": f"Bearer {first.json()['token']}"}
    result = client.get("/api/profile", headers=headers)
    assert result.status_code == 200
    assert result.json()["diet"] == "eggetarian"
    assert result.json()["default_budget"] == 500


def test_eval_token_accepts_all_diet_values(client):
    for diet in ("veg", "jain", "eggetarian", "nonveg"):
        response = client.post(
            "/api/eval/token",
            json={"diet": diet, "allergens": [], "city": "Delhi", "budget": 500},
        )
        assert response.status_code == 200
        assert set(response.json()) == {"token"}


def test_eval_token_rejects_unknown_diet(client):
    response = client.post(
        "/api/eval/token",
        json={"diet": "vegan-ish", "allergens": [], "city": "Delhi", "budget": 500},
    )
    assert response.status_code == 422