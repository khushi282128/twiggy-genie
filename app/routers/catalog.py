from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.dependencies import get_current_user
from app.db import get_db
from app.models import Profile, Restaurant, User
from app.schemas import CatalogFilters, RestaurantMenuResponse, RestaurantSearchResponse
from app.services.catalog import (
    RestaurantClosedError,
    RestaurantNotFoundError,
    get_restaurant_menu,
    search_restaurants,
)

router = APIRouter(prefix="/api/restaurants", tags=["restaurants"])


@router.get("/cities", response_model=list[str])
def list_restaurant_cities(db: Session = Depends(get_db)) -> list[str]:
    return list(db.scalars(select(Restaurant.city).distinct().order_by(Restaurant.city)))


@router.get("/search", response_model=RestaurantSearchResponse)
def search_restaurants_route(
    filters: Annotated[CatalogFilters, Query()],
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RestaurantSearchResponse:
    profile = db.query(Profile).filter(Profile.user_id == user.id).one()
    return search_restaurants(db, profile, filters)


@router.get("/{restaurant_id}/menu", response_model=RestaurantMenuResponse)
def get_menu_route(
    restaurant_id: str,
    filters: Annotated[CatalogFilters, Query()],
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RestaurantMenuResponse:
    profile = db.query(Profile).filter(Profile.user_id == user.id).one()
    try:
        return get_restaurant_menu(db, profile, restaurant_id, filters)
    except RestaurantNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant not found",
        ) from None
    except RestaurantClosedError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Restaurant is currently unavailable for ordering",
        ) from None