import pytest

from app.normalize import amount_variants, date_variants, parse_amount, parse_date


@pytest.mark.parametrize(
    "text,value",
    [
        ("1,947.00", 1947.0),
        ("1.947,00", 1947.0),
        ("$ 1,947.00", 1947.0),
        ("€2.100,00", 2100.0),
        ("0,84", 0.84),
        ("180,00", 180.0),
        ("2.100", 2100.0),
        ("12,500", 12500.0),
        ("95", 95.0),
        ("-40.50", -40.5),
        ("", None),
        ("n/a", None),
        (None, None),
    ],
)
def test_parse_amount(text, value):
    assert parse_amount(text) == value


@pytest.mark.parametrize(
    "text,iso",
    [
        ("2026-11-03", "2026-11-03"),
        ("12.11.2026", "2026-11-12"),
        ("Nov 20, 2026", "2026-11-20"),
        ("25 Nov 2026", "2026-11-25"),
        ("25 November 2026", "2026-11-25"),
        ("31.02.2026", None),
        ("soon", None),
    ],
)
def test_parse_date(text, iso):
    assert parse_date(text) == iso


def test_slash_dates_follow_the_configured_order():
    assert parse_date("03/04/2026", "DMY") == "2026-04-03"
    assert parse_date("03/04/2026", "MDY") == "2026-03-04"
    assert parse_date("13/25/2026", "DMY") is None


def test_variants_cover_us_and_eu_formats():
    assert {"1,947.00", "1.947,00", "1947.00"} <= amount_variants(1947.0)
    assert {"2026-11-12", "12.11.2026", "Nov 12, 2026", "12 Nov 2026"} <= date_variants(
        "2026-11-12"
    )
