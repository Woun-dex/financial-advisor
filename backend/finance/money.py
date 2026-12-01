"""Decimal parsing, rounding and currency handling."""

import re
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

ZERO = Decimal(0)
PRECISION = 50

_MINOR_UNITS = {
    **dict.fromkeys(
        "AED AUD BRL CAD CHF CNY CZK DKK EGP EUR GBP HKD HUF ILS INR MAD MXN NOK NZD "
        "PLN QAR RON SAR SEK SGD THB TRY USD ZAR".split(), 2
    ),
    **dict.fromkeys("CLP ISK JPY KRW VND XAF XOF".split(), 0),
    **dict.fromkeys("BHD IQD JOD KWD LYD OMR TND".split(), 3),
}

# Plain digits, or comma thousands separators; "." is the only decimal mark.
_NUMBER = re.compile(r"^[+-]?(\d{1,18}|\d{1,3}(,\d{3}){1,5})(\.\d{1,20})?$")


def minor_units(currency: str) -> Optional[int]:
    return _MINOR_UNITS.get(currency)


def parse_decimal(text: str) -> Optional[Decimal]:
    text = text.strip()
    if not _NUMBER.match(text):
        return None
    return Decimal(text.replace(",", ""))


def quantize(value: Decimal, places: int) -> Decimal:
    result = value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    return result.copy_abs() if result == 0 else result


def format_decimal(value: Decimal, places: int) -> str:
    return format(quantize(value, places), "f")
