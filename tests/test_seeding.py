from pathlib import Path

from sqlalchemy import func, select

from app.models import Dish, Profile, Restaurant, User
from app.services.seeding import seed_catalog


def test_seed_imports_catalog_and_is_idempotent(db_session):
    data_dir = Path(__file__).resolve().parents[1] / "data"
    assert seed_catalog(db_session, data_dir) == (120, 3000)
    assert db_session.scalar(select(func.count()).select_from(Restaurant)) == 120
    assert db_session.scalar(select(func.count()).select_from(Dish)) == 3000

    restaurant = db_session.get(Restaurant, "R001")
    dish = db_session.get(Dish, "D0001")
    assert restaurant is not None
    assert restaurant.lat == 13.04221
    assert dish is not None
    assert dish.restaurant_id == "R001"
    assert dish.restaurant.name == restaurant.name

    user = User(email="keep@example.com", password_hash="test-hash")
    user.profile = Profile(city="Bengaluru", diet="veg", allergens=[], default_budget=500)
    db_session.add(user)
    db_session.commit()

    assert seed_catalog(db_session, data_dir) == (120, 3000)
    assert db_session.scalar(select(func.count()).select_from(Restaurant)) == 120
    assert db_session.scalar(select(func.count()).select_from(Dish)) == 3000
    assert db_session.scalar(select(func.count()).select_from(User)) == 1