from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from .order_parser_en import EnglishOrderParser

if TYPE_CHECKING:
    import logging

    from .mail import Mail
    from .order import Charge, Payment


def parse_order(
    mail: Mail,
    *,
    logger: Optional[logging.Logger] = None,
) -> Optional[Payment | Charge]:
    parser = EnglishOrderParser()
    return parser.parse(mail, logger)
