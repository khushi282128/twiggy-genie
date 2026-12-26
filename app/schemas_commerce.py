from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas import DishSearchResult

OrderStatus = Literal[
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
    "CANCELLED",
]


class CartItemCommand(BaseModel):
    dish_id: str = Field(min_length=1, max_length=10)
    quantity: int = Field(ge=1, le=99)
    max_total: int | None = Field(default=None, gt=0)


class CartQuantityUpdate(BaseModel):
    quantity: int = Field(ge=1, le=99)
    max_total: int | None = Field(default=None, gt=0)


class CartItemResponse(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    line_total: int
    dish: DishSearchResult


class CartResponse(BaseModel):
    id: str
    restaurant_id: str | None
    version: int
    budget_limit: int
    request_budget: int | None
    total: int
    items: list[CartItemResponse]


class ClearCartResponse(BaseModel):
    cleared: bool
    version: int


class PreviewOrderRequest(BaseModel):
    max_total: int | None = Field(default=None, gt=0)


class OrderPreviewResponse(BaseModel):
    restaurant_id: str
    restaurant_name: str
    items: list[CartItemResponse]
    total: int
    estimated_eta_minutes: int
    confirmation_id: str
    expires_at: datetime
    requires_second_confirmation: bool


class ConfirmationActionRequest(BaseModel):
    confirmation_id: str = Field(min_length=20, max_length=128)


class ConfirmationActionResponse(BaseModel):
    confirmed: bool
    expires_at: datetime


class PlaceOrderRequest(BaseModel):
    confirmation_id: str = Field(min_length=20, max_length=128)


class OrderItemResponse(BaseModel):
    dish_id: str
    dish_name: str
    quantity: int
    unit_price: int
    line_total: int


class OrderResponse(BaseModel):
    id: str
    restaurant_id: str
    restaurant_name: str
    total: int
    status: OrderStatus
    placed_at: datetime
    accepted_at: datetime | None
    preparing_at: datetime | None
    out_for_delivery_at: datetime | None
    delivered_at: datetime | None
    cancelled_at: datetime | None
    estimated_eta_minutes: int
    items: list[OrderItemResponse]


class CancelOrderResponse(BaseModel):
    order: OrderResponse
    message: str