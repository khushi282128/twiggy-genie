from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

Diet = Literal["veg", "jain", "eggetarian", "nonveg"]


class SignupRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    address: str = Field(min_length=1, max_length=500)
    city: str = Field(min_length=1, max_length=100)
    diet: Diet
    allergens: list[str] = Field(default_factory=list)
    default_budget: int = Field(default=500, gt=0)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class AuthResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"


class ProfileUpdate(BaseModel):
    address: str = Field(min_length=1, max_length=500)
    city: str = Field(min_length=1, max_length=100)
    diet: Diet
    allergens: list[str] = Field(default_factory=list)
    default_budget: int = Field(default=500, gt=0)


class ProfileResponse(BaseModel):
    user_id: str
    address: str | None
    city: str
    diet: Diet
    allergens: list[str]
    default_budget: int

    model_config = ConfigDict(from_attributes=True)


class EvalTokenRequest(BaseModel):
    diet: Diet
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(min_length=1, max_length=100)
    budget: int = Field(default=500, gt=0)


class EvalTokenResponse(BaseModel):
    token: str


class CatalogFilters(BaseModel):
    city: str | None = Field(default=None, min_length=1, max_length=100)
    cuisine: str | None = Field(default=None, min_length=1, max_length=100)
    dish_type: Literal["veg", "egg", "nonveg"] | None = None
    spice_level: int | None = Field(default=None, ge=0, le=5)
    min_spice_level: int | None = Field(default=None, ge=0, le=5)
    max_price: int | None = Field(default=None, gt=0)
    min_rating: float | None = Field(default=None, ge=0, le=5)
    max_delivery_eta: int | None = Field(default=None, gt=0)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def validate_location_and_spice_filters(self) -> "CatalogFilters":
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be provided together")
        if self.spice_level is not None and self.min_spice_level is not None:
            raise ValueError("use either spice_level or min_spice_level, not both")
        return self


class DishSearchResult(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    distance_km: float
    delivery_eta_minutes: int

    model_config = ConfigDict(from_attributes=True)


class RestaurantSearchResult(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    price_band: int
    dishes: list[DishSearchResult]

    model_config = ConfigDict(from_attributes=True)


class RestaurantSearchResponse(BaseModel):
    count: int
    message: str
    results: list[RestaurantSearchResult]


class RestaurantMenuResponse(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    message: str
    dishes: list[DishSearchResult]