from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any, Literal, MutableMapping, Optional

from .order import Book, Charge, GrantedCoin, Payment

if TYPE_CHECKING:
    import datetime

    from .mail import Mail, MailType


TargetLanguage = Literal["jp", "en"]


class ParseLogger(logging.LoggerAdapter):
    def __init__(
        self,
        logger: logging.Logger,
        mail_id: int,
        language: TargetLanguage,
    ) -> None:
        super().__init__(logger)
        self._mail_id = mail_id
        self._language = language

    def process(
        self,
        msg: Any,
        kwargs: MutableMapping[str, Any],
    ) -> tuple[Any, MutableMapping[str, Any]]:
        return super().process(
            f"[mail: {self._mail_id}, {self._language}] {msg}",
            kwargs,
        )


class OrderParser(ABC):
    def parse(
        self,
        mail: Mail,
        logger: Optional[logging.Logger] = None,
    ) -> Optional[Payment | Charge]:
        return self._parse_impl(
            mail,
            ParseLogger(
                logger or logging.getLogger(__name__),
                mail.id,
                self._language(),
            ),
        )

    def _parse_impl(
        self,
        mail: Mail,
        logger: ParseLogger,
    ) -> Optional[Payment | Charge]:
        # mail type
        mail_type = mail.type()
        if mail_type not in ["Payment", "PreOrderPayment"]:
            logger.info("The mail is not a order")
            return None
        # order
        order = self._parse_order(mail, logger)
        if order is None:
            logger.error("The order is not found")
            return None
        # payment
        payment = self._parse_payment(order, mail_type, mail.date, logger)
        if payment is not None:
            return payment
        # charge
        charge = self._parse_charge(order, mail.date, logger)
        if charge is not None:
            return charge
        return None

    def _parse_payment(
        self,
        order: str,
        mail_type: MailType,
        mail_date: datetime.datetime,
        logger: ParseLogger,
    ) -> Optional[Payment]:
        # books
        books = self._parse_books(order, logger)
        if not books:
            return None
        # purchased date
        date = self._parse_purchased_date(order, logger)
        if date is None:
            logger.debug("Failed to parse the purchased date")
            date = mail_date
        # discount
        discount = self._parse_discount(order, logger) if mail_type == "Payment" else 0
        # tax
        tax = self._parse_tax(order, logger)
        # coin usage
        coin_usage = self._parse_coin_usage(order, logger)
        # granted coins
        granted_coins = self._parse_granted_coins(order, logger)
        # payment
        payment = Payment(
            date=date,
            books=books,
            discount=discount,
            tax=tax,
            coin_usage=coin_usage,
            granted_coins=granted_coins,
        )
        # check: subtotal
        subtotal = self._parse_subtotal(order, logger)
        if subtotal != payment.subtotal():
            logger.error(
                "Subtotals are not equal: %d != %d",
                subtotal,
                payment.subtotal(),
            )
        # check: total amount
        total_amount = self._parse_total_amount(order, logger)
        if total_amount != payment.total_amount():
            logger.error(
                "Total Amounts not equal: %d != %d",
                total_amount,
                payment.total_amount(),
            )
        # check: total payment
        total_payment = self._parse_total_payment(order, logger)
        if total_payment != payment.total_payment():
            logger.error(
                "Total Payments not equal: %d != %d",
                total_payment,
                payment.total_payment(),
            )
        return payment

    @abstractmethod
    def _parse_order(
        self,
        mail: Mail,
        logger: ParseLogger,
    ) -> Optional[str]: ...

    @abstractmethod
    def _parse_purchased_date(
        self,
        order: str,
        logger: ParseLogger,
    ) -> Optional[datetime.datetime]: ...

    @abstractmethod
    def _parse_books(
        self,
        order: str,
        logger: ParseLogger,
    ) -> list[Book]: ...

    @abstractmethod
    def _parse_discount(
        self,
        order: str,
        logger: ParseLogger,
    ) -> int: ...

    @abstractmethod
    def _parse_tax(
        self,
        order: str,
        logger: ParseLogger,
    ) -> int: ...

    @abstractmethod
    def _parse_coin_usage(
        self,
        order: str,
        logger: ParseLogger,
    ) -> int: ...

    @abstractmethod
    def _parse_granted_coins(
        self,
        order: str,
        logger: ParseLogger,
    ) -> list[GrantedCoin]: ...

    @abstractmethod
    def _parse_subtotal(
        self,
        order: str,
        logger: ParseLogger,
    ) -> int: ...

    @abstractmethod
    def _parse_total_amount(
        self,
        order: str,
        logger: ParseLogger,
    ) -> int: ...

    @abstractmethod
    def _parse_total_payment(
        self,
        order: str,
        logger: ParseLogger,
    ) -> int: ...

    @abstractmethod
    def _parse_charge(
        self,
        order: str,
        date: datetime.datetime,
        logger: ParseLogger,
    ) -> Optional[Charge]: ...

    @abstractmethod
    def _language(self) -> TargetLanguage: ...
