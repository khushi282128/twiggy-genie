import math
import re
import unicodedata

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import Dish, Profile, Restaurant
from app.schemas import (
    CatalogFilters,
    DishSearchResult,
    RestaurantMenuResponse,
    RestaurantSearchResponse,
    RestaurantSearchResult,
)

TRAVEL_SPEED_KMH = 25

ALLERGEN_ALIASES = {
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "ground_nut": "peanut",
    "ground_nuts": "peanut",
    "tree_nuts": "tree_nut",
    "milk": "dairy",
    "soya": "soy",
    "soybean": "soy",
    "soybeans": "soy",
    "eggs": "egg",
}


class RestaurantNotFoundError(LookupError):
    pass


class RestaurantClosedError(ValueError):
    pass


def normalize_allergen(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).casefold().strip()
    normalized = re.sub(r"[^a-z0-9]+", "_", normalized).strip("_")
    return ALLERGEN_ALIASES.get(normalized, normalized)


def haversine_distance_km(
    origin_latitude: float,
    origin_longitude: float,
    destination_latitude: float,
    destination_longitude: float,
) -> float:
    earth_radius_km = 6371.0088
    latitude_delta = math.radians(destination_latitude - origin_latitude)
    longitude_delta = math.radians(destination_longitude - origin_longitude)
    origin_latitude_radians = math.radians(origin_latitude)
    destination_latitude_radians = math.radians(destination_latitude)
    haversine = (
        math.sin(latitude_delta / 2) ** 2
        + math.cos(origin_latitude_radians)
        * math.cos(destination_latitude_radians)
        * math.sin(longitude_delta / 2) ** 2
    )
    return 2 * earth_radius_km * math.asin(math.sqrt(min(1.0, haversine)))


def _location_for_search(
    db: Session,
    restaurant: Restaurant,
    filters: CatalogFilters,
) -> tuple[float, float]:
    if filters.latitude is not None and filters.longitude is not None:
        return filters.latitude, filters.longitude

    centroid = db.execute(
        select(func.avg(Restaurant.lat), func.avg(Restaurant.lng)).where(
            func.lower(Restaurant.city) == restaurant.city.casefold()
        )
    ).one()
    if centroid[0] is None or centroid[1] is None:
        return restaurant.lat, restaurant.lng
    return float(centroid[0]), float(centroid[1])


def _diet_allows(profile: Profile, dish: Dish) -> bool:
    if profile.diet == "veg":
        return dish.veg_type == "veg"
    if profile.diet == "jain":
        return dish.veg_type == "veg" and dish.jain_friendly
    if profile.diet == "eggetarian":
        return dish.veg_type in {"veg", "egg"}
    return dish.veg_type in {"veg", "egg", "nonveg"}


def _allergens_allow(profile: Profile, dish: Dish) -> bool:
    profile_allergens = {normalize_allergen(item) for item in profile.allergens}
    dish_allergens = {normalize_allergen(item) for item in dish.allergens}
    return profile_allergens.isdisjoint(dish_allergens)


def dish_allowed_for_profile(profile: Profile, dish: Dish) -> bool:
    return _diet_allows(profile, dish) and _allergens_allow(profile, dish)


def _dish_result(
    dish: Dish,
    restaurant: Restaurant,
    origin: tuple[float, float],
) -> DishSearchResult:
    distance_km = haversine_distance_km(
        origin[0], origin[1], restaurant.lat, restaurant.lng
    )
    travel_minutes = math.ceil(distance_km / TRAVEL_SPEED_KMH * 60)
    return DishSearchResult(
        id=dish.id,
        restaurant_id=dish.restaurant_id,
        name=dish.name,
        veg_type=dish.veg_type,
        jain_friendly=dish.jain_friendly,
        spice_level=dish.spice_level,
        allergens=dish.allergens,
        price=dish.price,
        prep_minutes=dish.prep_minutes,
        rating=dish.rating,
        distance_km=round(distance_km, 2),
        delivery_eta_minutes=dish.prep_minutes + travel_minutes,
    )


def _matching_dishes(
    profile: Profile,
    restaurant: Restaurant,
    filters: CatalogFilters,
    origin: tuple[float, float],
) -> list[DishSearchResult]:
    effective_max_price = min(
        profile.default_budget,
        filters.max_price if filters.max_price is not None else profile.default_budget,
    )
    matching: list[DishSearchResult] = []
    for dish in sorted(restaurant.dishes, key=lambda item: item.id):
        if not dish_allowed_for_profile(profile, dish):
            continue
        if filters.dish_type is not None and dish.veg_type != filters.dish_type:
            continue
        if filters.spice_level is not None and dish.spice_level != filters.spice_level:
            continue
        if filters.min_spice_level is not None and dish.spice_level < filters.min_spice_level:
            continue
        if dish.price > effective_max_price:
            continue

        result = _dish_result(dish, restaurant, origin)
        if filters.max_delivery_eta is not None and result.delivery_eta_minutes > filters.max_delivery_eta:
            continue
        matching.append(result)
    return matching


def _restaurant_query(db: Session, city: str, filters: CatalogFilters) -> list[Restaurant]:
    statement = (
        select(Restaurant)
        .where(
            func.lower(Restaurant.city) == city.casefold(),
            Restaurant.is_open.is_(True),
        )
        .options(selectinload(Restaurant.dishes))
        .order_by(Restaurant.id)
    )
    if filters.cuisine is not None:
        statement = statement.where(func.lower(Restaurant.cuisine) == filters.cuisine.casefold())
    if filters.min_rating is not None:
        statement = statement.where(Restaurant.rating >= filters.min_rating)
    return list(db.scalars(statement).unique())


def search_restaurants(
    db: Session,
    profile: Profile,
    filters: CatalogFilters,
) -> RestaurantSearchResponse:
    city = filters.city or profile.city
    results: list[RestaurantSearchResult] = []
    for restaurant in _restaurant_query(db, city, filters):
        origin = _location_for_search(db, restaurant, filters)
        dishes = _matching_dishes(profile, restaurant, filters, origin)
        if not dishes:
            continue
        results.append(
            RestaurantSearchResult(
                id=restaurant.id,
                name=restaurant.name,
                city=restaurant.city,
                cuisine=restaurant.cuisine,
                rating=restaurant.rating,
                price_band=restaurant.price_band,
                dishes=dishes,
            )
        )
    message = (
        f"Found {len(results)} matching restaurant(s)."
        if results
        else "No restaurants matched all supplied filters and your profile constraints."
    )
    return RestaurantSearchResponse(count=len(results), message=message, results=results)


def get_restaurant_menu(
    db: Session,
    profile: Profile,
    restaurant_id: str,
    filters: CatalogFilters,
) -> RestaurantMenuResponse:
    restaurant = db.scalar(
        select(Restaurant)
        .where(Restaurant.id == restaurant_id)
        .options(selectinload(Restaurant.dishes))
    )
    if restaurant is None:
        raise RestaurantNotFoundError(restaurant_id)
    if not restaurant.is_open:
        raise RestaurantClosedError(restaurant_id)

    origin = _location_for_search(db, restaurant, filters)
    restaurant_matches = (
        (filters.city is None or filters.city.casefold() == restaurant.city.casefold())
        and (filters.cuisine is None or filters.cuisine.casefold() == restaurant.cuisine.casefold())
        and (filters.min_rating is None or restaurant.rating >= filters.min_rating)
    )
    dishes = (
        _matching_dishes(profile, restaurant, filters, origin)
        if restaurant_matches
        else []
    )
    message = (
        f"Found {len(dishes)} matching dish(es)."
        if dishes
        else "No dishes matched all supplied filters and your profile constraints."
    )
    return RestaurantMenuResponse(
        id=restaurant.id,
        name=restaurant.name,
        city=restaurant.city,
        cuisine=restaurant.cuisine,
        rating=restaurant.rating,
        message=message,
        dishes=dishes,
    )