from __future__ import annotations

import dataclasses
import datetime
import json
import re
import unicodedata
from typing import TYPE_CHECKING, Any, Type, TypeVar

import dacite

if TYPE_CHECKING:
    import pathlib

    from .mail import Mail


@dataclasses.dataclass(frozen=True)
class Book:
    title: str
    price: int


@dataclasses.dataclass(frozen=True)
class GrantedCoin:
    label: str
    coin: int


@dataclasses.dataclass(frozen=True)
class Payment:
    date: datetime.datetime
    books: list[Book]
    discount: int
    tax: int
    coin_usage: int
    granted_coins: list[GrantedCoin]

    def subtotal(self) -> int:
        return sum(book.price for book in self.books)

    def total_amount(self) -> int:
        return self.subtotal() + self.discount + self.tax

    def total_payment(self) -> int:
        return self.total_amount() + self.coin_usage

    def total_granted_coin(self) -> int:
        return sum(granted_coin.coin for granted_coin in self.granted_coins)


@dataclasses.dataclass(frozen=True)
class Charge:
    date: datetime.datetime
    item: str
    amount: int
    coin: int
    bonus_coin: int


def save_orders_as_json(
    path: pathlib.Path,
    orders: list[Payment | Charge],
) -> None:
    with path.open(mode="w", encoding="utf-8") as file:
        json.dump(
            [dataclasses.asdict(order) for order in orders],
            file,
            ensure_ascii=False,
            cls=OrdersJSONEncoder,
            indent=2,
        )
        file.write("\n")


class OrdersJSONEncoder(json.JSONEncoder):
    def default(self, o: Any) -> Any:
        if isinstance(o, datetime.datetime):
            return o.isoformat()
        return super().default(o)


def load_orders_from_json(
    path: pathlib.Path,
) -> list[Payment | Charge]:
    with path.open(mode="r", encoding="utf-8") as file:
        orders = json.load(file)
    return [to_order(order) for order in orders]


def to_order(data: Any) -> Payment | Charge:
    if "books" in data:
        return to_order_impl(Payment, data)
    return to_order_impl(Charge, data)


OrderT = TypeVar("OrderT")


def to_order_impl(
    data_class: Type[OrderT],
    data: dict,
) -> OrderT:
    return dacite.from_dict(
        data_class=data_class,
        data=data,
        config=dacite.Config(
            type_hooks={
                datetime.datetime: datetime.datetime.fromisoformat,
            },
            strict=True,
        ),
    )


def normalize_title(title: str) -> str:
    # replace
    title = title.translate(REPLACE_TABLE)
    # unicode
    title = unicodedata.normalize("NFKC", title)
    # hull width -> half width
    title = title.translate(FULLWIDTH_TO_HALFWIDTH_TABLE)
    # remove【...】
    title = re.sub(r"【[^【】]*(電子|特典|%OFF)[^【】]*】", "", title)
    title = re.sub(r"【(期間限定)?([^【】]+セット)】", r" \g<2>", title)
    title = title.strip()
    # '(N)' -> ' N'
    title = re.sub(r"\(([0-9]+)\)$", r" \g<1>", title)
    # ': N' -> ' N'
    title = re.sub(r": ([0-9]+)$", r" \g<1>", title)
    # '第?N巻' -> 'N'
    title = re.sub(r"第?([0-9]+)巻$", r"\g<1>", title)
    # consective spaces
    title = re.sub(r"\s+", " ", title)
    # ... -> …
    title = re.sub(r"\.{3}", "…", title)
    return title


# 〜(U+301C: wave dash) -> ～(U+FF5E: fullwidth tilda)
REPLACE_TABLE = str.maketrans(
    "\u301c",
    "\uff5e",
)


FULLWIDTH_TO_HALFWIDTH_TABLE = str.maketrans(
    "".join(chr(ord("！") + i) for i in range(94)) + "　・「」",
    "".join(chr(ord("!") + i) for i in range(94)) + " ･｢｣",
)
