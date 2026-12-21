from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class SignupIn(BaseModel):
    email: str = Field(min_length=5, max_length=200)
    name: str = Field(min_length=2, max_length=60)
    password: str = Field(min_length=8, max_length=200)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.strip().lower()
        if "@" not in v or v.startswith("@") or v.endswith("@") or " " in v:
            raise ValueError("enter a valid email address")
        return v


class LoginIn(BaseModel):
    email: str
    password: str


class BidIn(BaseModel):
    amount: int = Field(gt=0, le=2_000_000_000)


class ProxyIn(BaseModel):
    max_amount: int = Field(gt=0, le=2_000_000_000)


class CartAddIn(BaseModel):
    product_id: int
    qty: int = Field(default=1, ge=1, le=20)


class CartQtyIn(BaseModel):
    qty: int = Field(ge=0, le=20)


class PaymentIn(BaseModel):
    card_number: str = Field(min_length=1, max_length=40)


class ProductIn(BaseModel):
    """Create/edit payload for admins. Cross-field rules are checked in the service and again by
    the database CHECK constraints."""

    title: str = Field(min_length=3, max_length=200)
    description: str = Field(default="", max_length=5000)
    category_id: int
    specs: dict[str, str] = Field(default_factory=dict)
    tags: list[str] = Field(default_factory=list, max_length=12)
    images: list[str] = Field(default_factory=list, max_length=8)
    listing_type: Literal["fixed", "auction", "auction_buy_now"]
    price: int | None = Field(default=None, gt=0)
    stock: int = Field(default=1, ge=0, le=100000)
    starting_price: int | None = Field(default=None, gt=0)
    reserve_price: int | None = Field(default=None, gt=0)
    min_increment: int | None = Field(default=None, gt=0)
    buy_now_price: int | None = Field(default=None, gt=0)
    start_at: datetime | None = None
    end_at: datetime | None = None


class ProfileIn(BaseModel):
    name: str = Field(min_length=2, max_length=60)


class PasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=8, max_length=200)


class ReadIn(BaseModel):
    ids: list[int] | None = None


class DraftIn(BaseModel):
    notes: str = Field(min_length=10, max_length=1500)
