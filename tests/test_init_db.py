from sqlalchemy import create_engine, inspect, select

from app import models
from app.db import Base
from app.init_db import main as initialize_database
from app.models import User


def test_database_initializer_creates_missing_tables_and_preserves_rows(
    tmp_path, monkeypatch
):
    engine = create_engine(f"sqlite:///{tmp_path / 'additive-init.db'}")
    Base.metadata.create_all(bind=engine, tables=[User.__table__])
    with engine.begin() as connection:
        connection.execute(
            User.__table__.insert().values(
                id="existing-user",
                email="existing@example.com",
                password_hash="existing-hash",
            )
        )

    monkeypatch.setattr("app.init_db.engine", engine)
    initialize_database()

    table_names = set(inspect(engine).get_table_names())
    assert {
        "users",
        "profiles",
        "restaurants",
        "dishes",
        "carts",
        "cart_items",
        "orders",
        "order_items",
        "order_confirmations",
    }.issubset(table_names)
    with engine.connect() as connection:
        user = connection.execute(
            select(User.__table__).where(User.id == "existing-user")
        ).one()
    assert user.email == "existing@example.com"
    engine.dispose()