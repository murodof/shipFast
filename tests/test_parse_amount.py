"""T1 testlari: DATASET.md §5 "Money" qoidalari."""
from decimal import Decimal

import pytest

from shipfast.parsing import parse_amount


@pytest.mark.parametrize("value", [None, "", "   ", "\u00a0", "-", " - ", "n/a", "N/A", "na", "NULL", "None"])
def test_empty_values_return_none(value):
    assert parse_amount(value) is None


@pytest.mark.parametrize("value, expected", [
    # ajratuvchisiz
    ("1472800", "1472800.00"),
    ("0", "0.00"),
    # probellar, valyuta belgisi va so'zlari olib tashlanadi
    ("125 000", "125000.00"),
    ("75\u00a0500", "75500.00"),
    ("75\u202f500", "75500.00"),
    ("75\u2009500", "75500.00"),
    ("$12.50", "12.50"),
    ("98 000 so'm", "98000.00"),
    ("98 000 SOM", "98000.00"),
    ("59 900 UZS", "59900.00"),
    ("3.60 usd", "3.60"),
    ("2294.97 KZT", "2294.97"),
    # ikkala ajratuvchi bor: oxirgisi o'nlik
    ("1,250.50", "1250.50"),
    ("1.250,50", "1250.50"),
    ("1,234,567.8", "1234567.80"),
    # bitta ajratuvchi, keyin 1-2 raqam: o'nlik
    ("12,50", "12.50"),
    ("12,5", "12.50"),
    ("1 734,19", "1734.19"),
    ("1747.19", "1747.19"),
    # bitta ajratuvchi, keyin 3 raqam yoki bir necha marta: minglik
    ("125,000", "125000.00"),
    ("125.000", "125000.00"),
    ("1.250.000", "1250000.00"),
    ("1,996,000", "1996000.00"),
    # ishora
    ("-12,50", "-12.50"),
    ("-$1,250.50", "-1250.50"),
    ("$-5", "-5.00"),
    # matn bo'lmagan kirishlar
    (125, "125.00"),
    (-3, "-3.00"),
    (Decimal("12.5"), "12.50"),
])
def test_valid_amounts(value, expected):
    result = parse_amount(value)
    assert isinstance(result, Decimal)
    # str orqali solishtiramiz: Decimal("5") == Decimal("5.00"), bizga esa aniq 2 kasr kerak
    assert str(result) == expected


@pytest.mark.parametrize("value", [
    "free",
    "12.345.67",      # oxirgi guruh 3 xonali emas
    "1,2345",         # 4 raqam: o'nlik ham, minglik ham emas
    "1234,567",       # birinchi guruh 3 raqamdan uzun
    "1,250.505",      # 2 tadan ko'p kasr
    "1,25.50",        # noto'g'ri minglik guruhi
    "1250,000.50",
    "1.5,000.25",     # ajratuvchilar aralashgan
    "12.",
    ".50",
    "--5",
    "5-",
    "$",              # raqam yo'q
    "so'm",
    "1e5",
    "12 EUR",
    "\u0661\u0662",   # arabcha raqamlar
    Decimal("1.505"),
    Decimal("NaN"),
    Decimal("Infinity"),
    12.5,             # float qoidada yo'q
    True,
])
def test_invalid_amounts_raise_value_error(value):
    with pytest.raises(ValueError):
        parse_amount(value)
