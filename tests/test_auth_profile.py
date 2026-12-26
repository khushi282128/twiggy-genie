def signup(client, email: str, address: str = "12 MG Road") -> str:
    response = client.post(
        "/api/auth/signup",
        json={
            "email": email,
            "password": "correct-horse-battery",
            "address": address,
            "city": "Bengaluru",
            "diet": "veg",
            "allergens": ["peanut"],
            "default_budget": 600,
        },
    )
    assert response.status_code == 201
    return response.json()["access_token"]


def test_signup_login_and_authenticated_profile(client):
    token = signup(client, "one@example.com")
    profile_response = client.get(
        "/api/profile", headers={"Authorization": f"Bearer {token}"}
    )
    assert profile_response.status_code == 200
    assert profile_response.json()["allergens"] == ["peanut"]
    assert profile_response.json()["default_budget"] == 600

    login_response = client.post(
        "/api/auth/login",
        json={"email": "ONE@example.com", "password": "correct-horse-battery"},
    )
    assert login_response.status_code == 200
    assert login_response.json()["token_type"] == "bearer"

    assert client.post(
        "/api/auth/login", json={"email": "one@example.com", "password": "wrong-password"}
    ).status_code == 401
    assert client.get("/api/profile").status_code == 401


def test_profile_update_and_user_isolation(client):
    first_token = signup(client, "first@example.com", "First address")
    second_token = signup(client, "second@example.com", "Second address")

    update = client.put(
        "/api/profile",
        headers={"Authorization": f"Bearer {first_token}"},
        json={
            "address": "Updated address",
            "city": "Pune",
            "diet": "eggetarian",
            "allergens": ["soy"],
            "default_budget": 900,
        },
    )
    assert update.status_code == 200
    assert update.json()["city"] == "Pune"

    first_profile = client.get(
        "/api/profile", headers={"Authorization": f"Bearer {first_token}"}
    ).json()
    second_profile = client.get(
        "/api/profile", headers={"Authorization": f"Bearer {second_token}"}
    ).json()
    assert first_profile["address"] == "Updated address"
    assert second_profile["address"] == "Second address"
    assert first_profile["user_id"] != second_profile["user_id"]


def test_duplicate_signup_is_rejected(client):
    signup(client, "duplicate@example.com")
    duplicate = client.post(
        "/api/auth/signup",
        json={
            "email": "duplicate@example.com",
            "password": "correct-horse-battery",
            "address": "12 MG Road",
            "city": "Bengaluru",
            "diet": "veg",
        },
    )
    assert duplicate.status_code == 409