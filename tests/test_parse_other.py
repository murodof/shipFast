"""T2-T3 testlari: sana, vaqt, og'irlik, telefon (DATASET.md §5)."""
import datetime as dt

import pytest

from shipfast.parsing import normalize_phone, parse_date, parse_datetime, parse_weight


@pytest.mark.parametrize("value, expected", [
    ("2026-11-03 14:22", dt.datetime(2026, 11, 3, 14, 22)),
    ("2026-11-03T14:22:05", dt.datetime(2026, 11, 3, 14, 22, 5)),
    ("03.11.2026 14:22:05", dt.datetime(2026, 11, 3, 14, 22, 5)),
    ("11/03/2026 14:22", dt.datetime(2026, 11, 3, 14, 22)),
    ("  2026-11-03 14:22  ", dt.datetime(2026, 11, 3, 14, 22)),
    ("2026-11-03T22:00:00Z", dt.datetime(2026, 11, 4, 3, 0)),         # kun almashadi
    ("2026-11-03T14:22:05+03:00", dt.datetime(2026, 11, 3, 16, 22, 5)),
    ("2026-11-03T14:22:05+05:00", dt.datetime(2026, 11, 3, 14, 22, 5)),
    ("2026-11-03T14:22:05-02:30", dt.datetime(2026, 11, 3, 21, 52, 5)),
    ("1795879181", dt.datetime(2026, 11, 28, 20, 19, 41)),
    ("100000000", dt.datetime(1973, 3, 3, 14, 46, 40)),              # 9 raqam
])
def test_valid_datetimes(value, expected):
    result = parse_datetime(value)
    assert result == expected
    assert result.tzinfo is None


@pytest.mark.parametrize("parse", [parse_datetime, parse_date, parse_weight, normalize_phone])
@pytest.mark.parametrize("value", [None, "", "   "])
def test_empty_returns_none(parse, value):
    assert parse(value) is None


@pytest.mark.parametrize("value", [
    "31.11.2026 10:00", "2026-02-29 10:00", "13/01/2026 10:00", "2026-11-03", "03.11.2026",
    "2026-11-03 25:00", "2026-11-03 14:60", "2026-11-03 14:22:05 PM", "12345678", "123456789012",
    "2026-11-03T14:22:05+03:75", "0001-01-01T00:00:00+14:00", "yesterday", "n/a",
])
def test_invalid_datetimes(value):
    with pytest.raises(ValueError):
        parse_datetime(value)


@pytest.mark.parametrize("value", ["2026-11-05", "05.11.2026", "11/05/2026", " 2026-11-05 "])
def test_valid_dates(value):
    assert parse_date(value) == dt.date(2026, 11, 5)


@pytest.mark.parametrize("value", ["31.11.2026", "13/01/2026", "2026-11-05 10:00", "2026/11/05", "20261105", "soon"])
def test_invalid_dates(value):
    with pytest.raises(ValueError):
        parse_date(value)


@pytest.mark.parametrize("value, expected", [
    ("1.5", 1.5), ("1,5", 1.5), ("2.25 kg", 2.25), ("1500g", 1.5), ("0.7KG", 0.7), ("11361 G", 11.361),
    (" 3 ", 3.0), ("1.23456", 1.235), ("0", 0.0), ("-1.5", -1.5),
])
def test_valid_weights(value, expected):
    result = parse_weight(value)
    assert result == expected
    assert isinstance(result, float)


@pytest.mark.parametrize("value", ["heavy", "1,234.5", "1.2.3", "5 lb", "kg", "1.", "nan", "1 500"])
def test_invalid_weights(value):
    with pytest.raises(ValueError):
        parse_weight(value)


@pytest.mark.parametrize("value, expected", [
    ("+998 90 123 45 67", "+998901234567"),
    ("998901234567", "+998901234567"),
    ("90-123-45-67", "+998901234567"),
    ("(90) 123 4567", "+998901234567"),
    ("8 90 123-45-67", "+998901234567"),
    ("n/a", None),
    ("12345", None),
    ("7 90 123-45-67", None),       # 10 raqam, lekin 8 bilan boshlanmaydi
    ("997901234567", None),         # 12 raqam, lekin 998 emas
])
def test_phones(value, expected):
    assert normalize_phone(value) == expected
