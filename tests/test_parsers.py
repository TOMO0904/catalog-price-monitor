import pytest

from price_monitor import parsers
from tests.conftest import BASE, fixture_bytes

TRAVEL_URL = BASE + "catalogue/category/books/travel_2/index.html"


@pytest.mark.parametrize(
    "text, expected",
    [("£51.77", 51.77), ("Â£51.77", 51.77), ("£1,234.50", 1234.5), (" £0.99 ", 0.99), ("£7", 7.0)],
)
def test_parse_price(text, expected):
    assert parsers.parse_price(text) == expected


def test_parse_price_without_number_raises():
    with pytest.raises(ValueError):
        parsers.parse_price("Price on request")


@pytest.mark.parametrize(
    "classes, expected",
    [
        (["star-rating", "One"], 1),
        (["star-rating", "Three"], 3),
        (["star-rating", "Five"], 5),
        (["star-rating"], None),
        ([], None),
    ],
)
def test_parse_rating(classes, expected):
    assert parsers.parse_rating(classes) == expected


@pytest.mark.parametrize(
    "text, count, availability",
    [
        ("In stock (22 available)", 22, "In stock"),
        ("\n   In stock (1 available)\n", 1, "In stock"),
        ("In stock", None, "In stock"),
        ("  Out of stock ", None, "Out of stock"),
    ],
)
def test_stock_and_availability(text, count, availability):
    assert parsers.parse_stock_count(text) == count
    assert parsers.normalize_availability(text) == availability


def test_parse_categories_resolves_links_and_skips_root():
    categories = parsers.parse_categories(fixture_bytes("home.html"), BASE)
    assert [c.name for c in categories] == ["Travel", "Historical Fiction"]
    assert categories[0].url == BASE + "catalogue/category/books/travel_2/index.html"


def test_parse_listing_first_page():
    page = parsers.parse_listing(fixture_bytes("travel_page1.html"), TRAVEL_URL)
    assert page.next_url == BASE + "catalogue/category/books/travel_2/page-2.html"
    assert page.skipped == 1  # the card without a price
    first, second = page.products
    assert first == {
        "title": "Maps of Nowhere",
        "price_gbp": 51.77,
        "rating": 3,
        "availability": "In stock",
        "product_url": BASE + "catalogue/maps-of-nowhere_10/index.html",
    }
    # Full title comes from the title attribute, not the truncated link text.
    assert second["title"] == 'The "Quoted" Guide, Vol. 1 — £ Edition'
    assert second["price_gbp"] == 1234.5
    assert second["rating"] == 5


def test_parse_listing_last_page_has_no_next():
    url = BASE + "catalogue/category/books/travel_2/page-2.html"
    page = parsers.parse_listing(fixture_bytes("travel_page2.html"), url)
    assert page.next_url is None
    assert page.products[0]["availability"] == "Out of stock"
    assert page.products[0]["price_gbp"] == 9.99


def test_parse_detail():
    url = BASE + "catalogue/maps-of-nowhere_10/index.html"
    detail = parsers.parse_detail(fixture_bytes("product_maps.html"), url)
    assert detail == {
        "title": "Maps of Nowhere",
        "category": "Travel",
        "price_gbp": 51.77,
        "rating": 3,
        "availability": "In stock",
        "stock_count": 22,
        "upc": "a1b2c3d4e5f60708",
        "product_url": url,
    }


def test_parse_detail_rejects_non_product_page():
    with pytest.raises(ValueError):
        parsers.parse_detail(fixture_bytes("home.html"), BASE)
