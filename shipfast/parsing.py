"""T1–T3: parsing helpers. Rules: TASKS.md and DATASET.md."""
from __future__ import annotations

import datetime as dt
import re
from decimal import Decimal, InvalidOperation

EMPTY_AMOUNTS = ["", "-", "n/a", "na", "null", "none"]
TASHKENT_OFFSET = dt.timedelta(hours=5)

DATE_FORMATS = [
    (r"[0-9]{4}-[0-9]{2}-[0-9]{2}", "%Y-%m-%d"),
    (r"[0-9]{2}\.[0-9]{2}\.[0-9]{4}", "%d.%m.%Y"),
    (r"[0-9]{2}/[0-9]{2}/[0-9]{4}", "%m/%d/%Y"),
]


def parse_amount(value) -> Decimal | None:
    """T1. A money string (or int/Decimal) -> Decimal with exactly 2 decimals, None if empty, ValueError if invalid."""
    if value is None:
        return None
    if isinstance(value, (int, Decimal)) and not isinstance(value, bool):
        return _number_to_amount(Decimal(value))
    if not isinstance(value, str):
        raise ValueError(f"unsupported amount type: {value!r}")
    if value.strip().lower() in EMPTY_AMOUNTS:
        return None

    text = re.sub(r"\s|\$|so'm|som|uzs|usd|kzt", "", value, flags=re.IGNORECASE)
    negative = text.startswith("-")
    if negative:
        text = text[1:]

    last = max(text.rfind("."), text.rfind(","))
    has_both = "." in text and "," in text
    if has_both:
        is_decimal = True
    elif last == -1:
        is_decimal = False
    else:
        is_decimal = text.count(text[last]) == 1 and len(text[last + 1:]) != 3

    if is_decimal:
        whole = text[:last]
        fraction = text[last + 1:]
    else:
        whole = text
        fraction = "00"

    if "." in whole and "," in whole:
        raise ValueError(f"mixed separators: {value!r}")
    groups = re.split(r"[.,]", whole)
    if len(groups) > 1:
        if len(groups[0]) > 3:
            raise ValueError(f"bad thousands grouping: {value!r}")
        for group in groups[1:]:
            if len(group) != 3:
                raise ValueError(f"bad thousands grouping: {value!r}")

    for group in groups:
        if not re.fullmatch(r"[0-9]+", group):
            raise ValueError(f"invalid amount: {value!r}")
    if not re.fullmatch(r"[0-9]{1,2}", fraction):
        raise ValueError(f"invalid amount: {value!r}")

    amount = "".join(groups) + "." + fraction.ljust(2, "0")
    if negative:
        amount = "-" + amount
    return Decimal(amount)


def _number_to_amount(number: Decimal) -> Decimal:
    try:
        amount = number.quantize(Decimal("0.01"))
    except InvalidOperation:
        raise ValueError(f"invalid amount: {number!r}") from None
    if amount != number:
        raise ValueError(f"more than 2 decimals: {number!r}")
    return amount


def parse_datetime(value) -> dt.datetime | None:
    """T2. Any supported timestamp -> NAIVE datetime in Tashkent local time (UTC+5). None if empty."""
    text = _to_text(value)
    if not text:
        return None

    if re.fullmatch(r"[0-9]{9,11}", text):
        return dt.datetime(1970, 1, 1) + dt.timedelta(seconds=int(text)) + TASHKENT_OFFSET

    zone = None
    zone_match = re.search(r"(Z|[+-][0-9]{2}:[0-9]{2})$", text)
    if zone_match:
        zone = zone_match.group()
        text = text[:zone_match.start()]

    date_text, separator, time_text = text[:10], text[10:11], text[11:]
    if separator not in (" ", "T") or not re.fullmatch(r"[0-9]{2}:[0-9]{2}(:[0-9]{2})?", time_text):
        raise ValueError(f"unsupported datetime: {value!r}")
    if separator == "T" and "-" not in date_text:
        raise ValueError(f"unsupported datetime: {value!r}")

    time_parts = [int(part) for part in time_text.split(":")]
    result = dt.datetime.combine(parse_date(date_text), dt.time(*time_parts))
    if zone is None:
        return result

    try:
        return result - _zone_offset(zone) + TASHKENT_OFFSET
    except OverflowError:
        raise ValueError(f"datetime out of range: {value!r}") from None


def _zone_offset(zone: str) -> dt.timedelta:
    if zone == "Z":
        return dt.timedelta(0)
    hours = int(zone[1:3])
    minutes = int(zone[4:6])
    if hours > 23 or minutes > 59:
        raise ValueError(f"invalid time zone: {zone!r}")
    offset = dt.timedelta(hours=hours, minutes=minutes)
    if zone[0] == "-":
        return -offset
    return offset


def parse_date(value) -> dt.date | None:
    """T2. YYYY-MM-DD, DD.MM.YYYY or MM/DD/YYYY -> date. None if empty."""
    text = _to_text(value)
    if not text:
        return None
    for shape, date_format in DATE_FORMATS:
        if re.fullmatch(shape, text):
            return dt.datetime.strptime(text, date_format).date()
    raise ValueError(f"unsupported date: {value!r}")


def parse_weight(value) -> float | None:
    """T3. '1.5', '1,5', '2.25 kg', '1500g' -> kilograms rounded to 3 decimals. None if empty."""
    text = _to_text(value).lower()
    if not text:
        return None

    in_grams = False
    if text.endswith("kg"):
        text = text[:-2].rstrip()
    elif text.endswith("g"):
        text = text[:-1].rstrip()
        in_grams = True

    if not re.fullmatch(r"-?[0-9]+([.,][0-9]+)?", text):
        raise ValueError(f"invalid weight: {value!r}")
    number = float(text.replace(",", "."))
    if in_grams:
        number = number / 1000
    return round(number, 3)


def normalize_phone(value) -> str | None:
    """T3. Any Uzbek phone spelling -> '+998XXXXXXXXX', or None if it isn't a valid Uzbek number."""
    digits = re.sub(r"[^0-9]", "", _to_text(value))
    if len(digits) == 12 and digits.startswith("998"):
        return "+" + digits
    if len(digits) == 9:
        return "+998" + digits
    if len(digits) == 10 and digits.startswith("8"):
        return "+998" + digits[1:]
    return None


def _to_text(value) -> str:
    if value is None:
        return ""
    return str(value).strip()
