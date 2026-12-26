import json
from pathlib import Path

from sqlalchemy.orm import Session

from app.models import Dish, Restaurant


def seed_catalog(db: Session, data_dir: Path) -> tuple[int, int]:
    restaurants = json.loads((data_dir / "restaurants.json").read_text(encoding="utf-8"))
    dishes = json.loads((data_dir / "dishes.json").read_text(encoding="utf-8"))

    for row in restaurants:
        db.merge(Restaurant(**row))
    for row in dishes:
        db.merge(Dish(**row))

    db.commit()
    return len(restaurants), len(dishes)