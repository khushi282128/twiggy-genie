from pathlib import Path

from app.db import Base, engine, SessionLocal
from app import models  # noqa: F401
from app.services.seeding import seed_catalog


def main() -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        restaurant_count, dish_count = seed_catalog(db, Path(__file__).resolve().parent.parent / "data")
    print(f"Seeded {restaurant_count} restaurants and {dish_count} dishes.")


if __name__ == "__main__":
    main()