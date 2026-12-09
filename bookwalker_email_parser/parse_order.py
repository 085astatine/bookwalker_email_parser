from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Optional

from .order_parser_en import EnglishOrderParser
from .order_parser_jp import JapaneseOrderParser

if TYPE_CHECKING:
    from .mail import Mail
    from .order import Charge, Payment
    from .order_parser import OrderParser, TargetLanguage


def parse_order(
    mail: Mail,
    *,
    languages: Optional[list[TargetLanguage]] = None,
    logger: Optional[logging.Logger] = None,
) -> Optional[Payment | Charge]:
    logger = logger or logging.getLogger(__name__)
    # default language: "jp"
    if not languages:
        languages = ["jp"]
    if not languages:
        logger.warn("No language passed to parse_order()")
        return None
    for language in languages:
        parser: OrderParser
        match language:
            case "jp":
                parser = JapaneseOrderParser()
            case "en":
                parser = EnglishOrderParser()
            case _:
                logger.error(
                    'Unexpected language ("%s") passed to parse_order()',
                    language,
                )
                return None
        order = parser.parse(mail, logger)
        if order is not None:
            return order
    return None
