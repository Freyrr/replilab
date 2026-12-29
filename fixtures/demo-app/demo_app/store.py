"""Dati sintetici in memoria: ogni riavvio riparte dallo stesso stato."""

from dataclasses import dataclass
from typing import Literal

Role = Literal["admin", "viewer"]
Status = Literal["draft", "confirmed", "shipped", "cancelled"]

TRANSITIONS: dict[Status, tuple[Status, ...]] = {
    "draft": ("confirmed", "cancelled"),
    "confirmed": ("shipped", "cancelled"),
    "shipped": (),
    "cancelled": (),
}


@dataclass(frozen=True)
class User:
    username: str
    password: str
    role: Role
    one_time_code: str = ""


@dataclass(frozen=True)
class Customer:
    id: int
    name: str
    email: str


@dataclass
class Order:
    id: int
    customer_id: int
    description: str
    status: Status = "draft"


class InvalidTransition(Exception):
    pass


class Store:
    def __init__(self) -> None:
        # Account di prova: valgono solo per questa app locale.
        self.users = {
            "admin": User("admin", "demo-admin", "admin"),
            "viewer": User("viewer", "demo-viewer", "viewer"),
            "mfa": User("mfa", "demo-mfa", "viewer", one_time_code="246810"),
        }
        self.customers = {
            1: Customer(1, "Cliente Uno", "uno@example.test"),
            2: Customer(2, "Cliente Due", "due@example.test"),
        }
        self.orders = {
            1: Order(1, 1, "Dieci sedie", "confirmed"),
            2: Order(2, 1, "Due scrivanie"),
            3: Order(3, 2, "Una lampada", "shipped"),
        }

    def create_order(self, customer_id: int, description: str) -> Order:
        if customer_id not in self.customers:
            raise KeyError(customer_id)
        order = Order(max(self.orders) + 1, customer_id, description)
        self.orders[order.id] = order
        return order

    def change_status(self, order_id: int, status: Status) -> Order:
        order = self.orders[order_id]
        if status not in TRANSITIONS[order.status]:
            raise InvalidTransition(f"{order.status} -> {status}")
        order.status = status
        return order
