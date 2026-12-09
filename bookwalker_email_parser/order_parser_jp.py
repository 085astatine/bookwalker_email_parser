from __future__ import annotations

import datetime
import re
import zoneinfo
from typing import TYPE_CHECKING, Optional, override

from .order import Book, Charge, GrantedCoin
from .order_parser import OrderParser, ParseLogger, TargetLanguage

if TYPE_CHECKING:
    from .mail import Mail


class JapaneseOrderParser(OrderParser):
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
        return parse_price_with_key(
            "Coupon Discount",
            order,
            logger,
            pattern="クーポン割引",
        )

    @override
    def _parse_tax(
        self,
        order: str,
        logger: ParseLogger,
    ) -> int:
        return parse_price_with_key(
            "Tax",
            order,
            logger,
            pattern="消費税額",
        )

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
            pattern=r"コイン利用\(1コイン=1円\)",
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
        return parse_price_with_key(
            "Subtotal",
            order,
            logger,
            pattern="商品合計金額",
        )

    @override
    def _parse_total_amount(
        self,
        order: str,
        logger: ParseLogger,
    ) -> int:
        return parse_price_with_key(
            "Total Amount",
            order,
            logger,
            pattern="お買い物金額合計",
        )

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
            pattern="お支払合計",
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
        return "jp"


def parse_order(text: str) -> Optional[str]:
    match = re.search(
        r"""
        ^【ご注文内容】\r?$\n
        ^━+\r?$\n
        (
            (^([■※ 　].+)?\r?$\n)+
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
        ^■(購入日時|決済日時)[ 　]*：[ 　]*
        (?P<year>[0-9]{4})/(?P<month>[0-9]{2})/(?P<day>[0-9]{2})
        \ (?P<hour>[0-9]{2}):(?P<minute>[0-9]{2})$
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
        tzinfo=zoneinfo.ZoneInfo("Asia/Tokyo"),
    )


def parse_books(
    text: str,
    logger: ParseLogger,
) -> list[Book]:
    books: list[Book] = []
    for match in re.finditer(
        r"""
        ^■商品名[ 　]*：[ 　]*(?P<title>.+)$\n
        ^■価格[ 　]*：[ 　]*(?P<price>.+)$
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
    granted_coins: list[GrantedCoin] = []
    # ■お買い物（電子書籍）　　　： xxコイン（通常）
    # ■会員ランクボーナス　　　　： xxxコイン（期間限定）
    # 　- ランク ： XXXX （ボーナス付与率 ： xx%）
    # 　- 利用期限YYYY年MM月末まで
    # ■ボーナスコイン　　　　　　： xxxコイン（期間限定）
    # 　- 利用期限YYYY年MM月末まで
    # 　※増量コインの付与条件および付与率は、決済時のキャンペーン等に準じます。
    # ■ボーナスコイン　　　　　　： xxxコイン（期間限定）
    # 　- 利用期限2018年04月末まで
    if match := re.search(
        r"""
        ^■お買い物（電子書籍）[ 　]*：[ 　]*(?P<coin>[0-9,]+)コイン（通常）$\n
        (?P<items>
            (
                ^■(会員ランクボーナス|増量コイン|ボーナスコイン)[ 　]*
                ：[ 　]*[0-9,]+コイン（期間限定）$\n
                (^　[※-].+$\n)*
            )*
        )?
        """,
        text,
        flags=re.VERBOSE | re.MULTILINE,
    ):
        granted_coins.append(
            GrantedCoin(
                label="unlimited",
                coin=int(match.group("coin").replace(",", "")),
            )
        )
        if match.group("items"):
            for item_match in re.finditer(
                r"""
                ^■(会員ランクボーナス|増量コイン|ボーナスコイン)[ 　]*
                ：[ 　]*(?P<coin>[0-9,]+)コイン（期間限定）$\n
                (^　[※-].+$\n)*
                """,
                match.group("items"),
                flags=re.VERBOSE | re.MULTILINE,
            ):
                coin = int(item_match.group("coin").replace(",", ""))
                if coin == 0:
                    continue
                label = "limited"
                # 利用期限{year}年{month}月末まで
                if limit_match := re.search(
                    r"利用期限(?P<year>[0-9]{4})年(?P<month>[0-9]{2})月末まで",
                    item_match.group(),
                ):
                    year = int(limit_match.group("year"))
                    month = int(limit_match.group("month"))
                    label += f" {year:04d}/{month:02d}"
                if rank_match := re.search(
                    r"ランク ： (?P<rank>.+) （ボーナス付与率 ： (?P<percent>[0-9]+)%）",
                    item_match.group(),
                ):
                    rank = rank_match.group("rank")
                    percent = int(rank_match.group("percent"))
                    label += f" {rank}({percent}%)"
                granted_coins.append(GrantedCoin(label=label, coin=coin))
    # ■付与コイン　　　　　　　　： xxxコイン
    # 　- xxxコイン（期間限定YYYY年MM月末） xx%
    #
    # ■付与コイン　　　　　　　　： xxxコイン
    # 　┗ xxxコイン（期間限定YYYY年MM月末） xx%
    elif match := re.search(
        r"""
        ^■付与コイン[ 　]*：[ 　]*(?P<total>[0-9,]+)コイン$\n
        (?P<items>(^[ 　][-┗].+$\n)+)
        """,
        text,
        flags=re.VERBOSE | re.MULTILINE,
    ):
        total_coins = int(match.group("total").replace(",", ""))
        if match.group("items"):
            # 　- xxxコイン（期間限定YYYY年MM月末） xx%
            # 　┗ xxxコイン（期間限定YYYY年MM月末） xx%
            for item_match in re.finditer(
                r"""
                ^[ 　][-┗][ 　]*(?P<coin>[0-9,]+)コイン
                （期間限定(?P<year>[0-9]{4})年(?P<month>[0-9]{2})月末）
                [ 　]*(?P<percent>[0-9]+)%$
                """,
                match.group("items"),
                flags=re.VERBOSE | re.MULTILINE,
            ):
                coin = int(item_match.group("coin").replace(",", ""))
                year = int(item_match.group("year"))
                month = int(item_match.group("month"))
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
    else:
        logger.info("No Granted Coins")
    # loger
    if granted_coins:
        logger.info(
            "Granted Coins: %s (total %d)",
            ", ".join(f"{x.coin}({x.label})" for x in granted_coins),
            sum(granted_coin.coin for granted_coin in granted_coins),
        )
    return granted_coins


def parse_charge(
    text: str,
    date: datetime.datetime,
    logger: ParseLogger,
) -> Optional[Charge]:
    # ■商品内容　　： BOOK☆WALKER コイン xxx円分 ....
    #
    # ■数量　　　　： x
    # ■おまけコイン： xxx
    # ■お支払合計　： xxx円
    match = re.search(
        r"""
        ^■商品内容[ 　]*：[ 　]*(?P<item>BOOK☆WALKER[ 　]*(期間限定)?コイン[ 　]*[0-9,]+円分).*$\n
        (^$\n)?
        ^■数量[ 　]*：[ 　]*(?P<amount>[0-9,]+)$\n
        ^■おまけコイン[ 　]*：[ 　]*(?P<bonus_coin>[0-9,]+)$\n
        ^■お支払合計[ 　]*：[ 　]*(?P<total_payment>[0-9,]+)円$\n
        """,
        text,
        flags=re.VERBOSE | re.MULTILINE,
    )
    if match is None:
        logger.error("Failed to parse email as a charge")
        return None
    item = match.group("item")
    amount = int(match.group("amount").replace(",", ""))
    bonus_coin = int(match.group("bonus_coin").replace(",", ""))
    total_payment = int(match.group("total_payment").replace(",", ""))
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


def parse_price(
    text: str,
    logger: ParseLogger,
) -> int:
    match = re.match(
        r"(?P<value>-?[0-9,]+)円([ 　]*（\+税）)?",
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
        rf"^■{pattern}[ 　]*[:：][ 　]*(?P<value>.+)$",
        text,
        flags=re.MULTILINE,
    )
    if match:
        value = parse_price(match.group("value"), logger)
        logger.info("%s: %d", key, value)
        return value
    logger.error("Failed to parse %s", key)
    return 0
