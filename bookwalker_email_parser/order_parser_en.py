from __future__ import annotations

import datetime
import re
import zoneinfo
from typing import TYPE_CHECKING, Optional, override

from .order import Book, Charge, GrantedCoin
from .order_parser import OrderParser, ParseLogger, TargetLanguage

if TYPE_CHECKING:
    from .mail import Mail


class EnglishOrderParser(OrderParser):
    @override
    def _parse_order(
        self,
        mail: Mail,
        logger: ParseLogger,
    ) -> Optional[str]:
        return parse_order(mail.body)

    @override
    def _parse_purchased_date(
        self,
        order: str,
        logger: ParseLogger,
    ) -> Optional[datetime.datetime]:
        return parse_purchased_date(order)

    @override
    def _parse_books(
        self,
        order: str,
        logger: ParseLogger,
    ) -> list[Book]:
        return parse_books(order, logger)

    @override
    def _parse_discount(
        self,
        order: str,
        logger: ParseLogger,
    ) -> int:
        return parse_price_with_key("Coupon Discount", order, logger)

    @override
    def _parse_tax(
        self,
        order: str,
        logger: ParseLogger,
    ) -> int:
        return parse_price_with_key("Tax", order, logger)

    @override
    def _parse_coin_usage(
        self,
        order: str,
        logger: ParseLogger,
    ) -> int:
        return parse_price_with_key(
            "Coin Usage",
            order,
            logger,
            pattern="Coin Usage[^：]*",
        )

    @override
    def _parse_granted_coins(
        self,
        order: str,
        logger: ParseLogger,
    ) -> list[GrantedCoin]:
        return parse_granted_coins(order, logger)

    @override
    def _parse_subtotal(
        self,
        order: str,
        logger: ParseLogger,
    ) -> int:
        return parse_price_with_key("Subtotal", order, logger)

    @override
    def _parse_total_amount(
        self,
        order: str,
        logger: ParseLogger,
    ) -> int:
        return parse_price_with_key("Total Amount", order, logger)

    @override
    def _parse_total_payment(
        self,
        order: str,
        logger: ParseLogger,
    ) -> int:
        return parse_price_with_key(
            "Total Payment",
            order,
            logger,
            pattern="(Payment Total|Total Payment)",
        )

    @override
    def _parse_charge(
        self,
        order: str,
        date: datetime.datetime,
        logger: ParseLogger,
    ) -> Optional[Charge]:
        return parse_charge(order, date, logger)

    @override
    def _language(self) -> TargetLanguage:
        return "en"


def parse_order(text: str) -> Optional[str]:
    match = re.search(
        r"""
        ^\[Your\ Order\]\r?$\n
        ^━+\r?$\n
        (
            (^([■\* 　].+)?\r?$\n)+
            ^━+\r?$\n
        )+
        """,
        text,
        flags=re.VERBOSE | re.MULTILINE,
    )
    if match:
        text = match.group()
        if "\r\n" in text:
            text = text.replace("\r\n", "\n")
        return text
    return None


def parse_purchased_date(
    text: str,
) -> Optional[datetime.datetime]:
    match = re.search(
        r"""
        ^■Purchased\ Date\ *：\ *
        (?P<year>[0-9]{4})/(?P<month>[0-9]{2})/(?P<day>[0-9]{2})
        \ (?P<hour>[0-9]{2}):(?P<minute>[0-9]{2})\ \((?P<timezone>.+)\)$
        """,
        text,
        flags=re.VERBOSE | re.MULTILINE,
    )
    if match is None:
        return None
    return datetime.datetime(
        year=int(match.group("year")),
        month=int(match.group("month")),
        day=int(match.group("day")),
        hour=int(match.group("hour")),
        minute=int(match.group("minute")),
        second=0,
        tzinfo=zoneinfo.ZoneInfo(
            TIMEZONE_DICT.get(
                match.group("timezone"),
                match.group("timezone"),
            )
        ),
    )


def parse_books(
    text: str,
    logger: ParseLogger,
) -> list[Book]:
    books: list[Book] = []
    for match in re.finditer(
        r"""
        ^■(Title|Item|Title\ /\ Item)\ *：\ *(?P<title>.+)$\n
        ^■Price\ *：\ *(?P<price>.+)$
        """,
        text,
        flags=re.VERBOSE | re.MULTILINE,
    ):
        book = Book(
            title=match.group("title"),
            price=parse_price(match.group("price"), logger),
        )
        logger.info('book: "%s" %d', book.title, book.price)
        books.append(book)
    return books


def parse_granted_coins(
    text: str,
    logger: ParseLogger,
) -> list[GrantedCoin]:
    match = re.search(
        r"""
        ^■Granted\ Coin(\(s\))?\ *：\ *(?P<total>[0-9,]+)\ [Cc]oin(s|\(s\))$\n
        (
            (?P<items1>(^[ 　]*\*.+$\n)+)
            |
            (?P<items2>(^[ 　]*[-┗].+$\n)+)
        )?
        """,
        text,
        flags=re.VERBOSE | re.MULTILINE,
    )
    granted_coins: list[GrantedCoin] = []
    if match is None:
        logger.info("No Granted Coins")
        return granted_coins
    total_coins = int(match.group("total").replace(",", ""))
    if match.group("items1"):
        # *Limited Time Coin valid through end of {month}, {year} (JST) : {coin} Coin(s)
        for item_match in re.finditer(
            r"""
            ^[ 　]*\*Limited\ Time\ Coin\ valid\ through\ end\ of
            \ (?P<month>[A-Z][a-z]+),\ (?P<year>[0-9]{4})\ \(JST\)
            \ :\ (?P<coin>[0-9,]+)\ Coin\(s\)$
            """,
            match.group("items1"),
            flags=re.VERBOSE | re.MULTILINE,
        ):
            coin = int(item_match.group("coin").replace(",", ""))
            year = int(item_match.group("year"))
            month = MONTH_NAMES.index(item_match.group("month"))
            granted_coins.append(
                GrantedCoin(
                    label=f"limited {year:04d}/{month:02d}",
                    coin=coin,
                )
            )
        # unlimited coin
        unlimited_coin = total_coins - sum(x.coin for x in granted_coins)
        if unlimited_coin > 0:
            granted_coins.insert(
                0,
                GrantedCoin(label="unlimited", coin=unlimited_coin),
            )
    if match.group("items2"):
        # - xxx coins (Valid through end of {month}, {year} JST)  xx%
        # ┗ xxx coins (Valid through end of {month}, {year} JST)  xx%
        # ┗ xxx coin(s) (Valid until the end of {month}, {year} JST)  xx%
        for item_match in re.finditer(
            r"""
            ^[ 　][-┗]\ (?P<coin>[0-9,]+)\ coin(s|\(s\))
            \ \(Valid\ (through|until\ the)\ end\ of
            \ (?P<month>[A-Z][a-z]+),\ (?P<year>[0-9]{4})\ JST\)
            [ ]+(?P<percent>[0-9]+)%$
            """,
            match.group("items2"),
            flags=re.VERBOSE | re.MULTILINE,
        ):
            coin = int(item_match.group("coin").replace(",", ""))
            year = int(item_match.group("year"))
            month = MONTH_NAMES.index(item_match.group("month"))
            percent = int(item_match.group("percent"))
            granted_coins.append(
                GrantedCoin(
                    label=f"limited {year:04d}/{month:02d} {percent}%",
                    coin=coin,
                )
            )
        # check: total
        total = sum(x.coin for x in granted_coins)
        if total != total_coins:
            logger.error(
                "Total granted coins are not equal: %d != %d",
                total_coins,
                total,
            )
    # logger
    if granted_coins:
        logger.info(
            "Granted Coins: %s (total %d)",
            ", ".join(f"{x.coin}({x.label})" for x in granted_coins),
            total_coins,
        )
    else:
        logger.info("No Granted Coins")
    return granted_coins


def parse_charge(
    text: str,
    date: datetime.datetime,
    logger: ParseLogger,
) -> Optional[Charge]:
    match = re.search(
        r"""
        ^■Item\ *:\ *(?P<item>BOOK☆WALKER\ (期間限定)?コイン\ [0-9,]+円分).+$\n
        (^$\n)*
        ^■Amount\ *:\ *(?P<amount>[0-9]+)$\n
        ^■Bonus\ Coin\ *:\ *(?P<bonus_coin>[0-9,]+)$
        """,
        text,
        flags=re.VERBOSE | re.MULTILINE,
    )
    if match is None:
        logger.error("Failed to parse email as a charge")
        return None
    item = match.group("item")
    amount = int(match.group("amount"))
    bonus_coin = int(match.group("bonus_coin").replace(",", ""))
    total_payment = parse_price_with_key("Total Payment", text, logger)
    logger.info(
        'Charge: "%s" x %d, %d + %d(bonus)',
        item,
        amount,
        total_payment,
        bonus_coin,
    )
    return Charge(
        date=date,
        item=item,
        amount=amount,
        coin=total_payment,
        bonus_coin=bonus_coin,
    )


TIMEZONE_DICT: dict[str, str] = {
    "JST": "Asia/Tokyo",
}

MONTH_NAMES: list[str] = [
    "",
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]


def parse_price(
    text: str,
    logger: ParseLogger,
) -> int:
    match = re.match(
        r"JPY\s*(?P<value>-?[0-9,]+)(\s*\(+Tax\))?",
        text,
    )
    if match:
        return int(match.group("value").replace(",", ""))
    logger.error("Failed to parse price: %s", text)
    return 0


def parse_price_with_key(
    key: str,
    text: str,
    logger: ParseLogger,
    *,
    pattern: Optional[str] = None,
) -> int:
    pattern = pattern or key
    match = re.search(
        rf"^■{pattern}\s*[:：]\s*(?P<value>.+)$",
        text,
        flags=re.MULTILINE,
    )
    if match:
        value = parse_price(match.group("value"), logger)
        logger.info("%s: %d", key, value)
        return value
    logger.error("Failed to parse %s", key)
    return 0
