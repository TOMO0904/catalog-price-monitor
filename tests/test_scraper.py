import pytest

from price_monitor.fetcher import PoliteFetcher
from price_monitor.scraper import CatalogScraper
from tests.conftest import BASE, FakeSession, make_response


def make_scraper(routes, clock):
    session = FakeSession(routes)
    fetcher = PoliteFetcher(BASE, session=session, sleep=clock.sleep, clock=clock)
    scraper = CatalogScraper(fetcher, now=lambda: "2026-01-01T00:00:00Z", timer=clock)
    return scraper, session


def test_scrapes_all_categories_and_follows_pagination(site_routes, clock):
    scraper, session = make_scraper(site_routes, clock)
    rows, stats = scraper.scrape()
    assert [r["title"] for r in rows] == [
        "Maps of Nowhere",
        'The "Quoted" Guide, Vol. 1 — £ Edition',
        "Last Train Home",
        "Old Harbour",
    ]
    assert {r["category"] for r in rows} == {"Travel", "Historical Fiction"}
    assert stats.categories == 2
    assert stats.listing_pages == 3
    assert stats.products == 4
    assert stats.skipped_items == 1
    assert stats.failed_requests == 0
    assert all(r["scraped_at"] == "2026-01-01T00:00:00Z" for r in rows)
    assert all(r["upc"] is None and r["stock_count"] is None for r in rows)
    # No detail pages without --details.
    assert not any("maps-of-nowhere" in url for url in session.calls)


def test_category_filter_and_max_pages(site_routes, clock):
    scraper, session = make_scraper(site_routes, clock)
    rows, stats = scraper.scrape(categories=["travel"], max_pages=1)
    assert stats.categories == 1
    assert stats.listing_pages == 1
    assert len(rows) == 2
    assert BASE + "catalogue/category/books/travel_2/page-2.html" not in session.calls


def test_unknown_category_is_an_error(site_routes, clock):
    scraper, _ = make_scraper(site_routes, clock)
    with pytest.raises(ValueError, match="Poetry"):
        scraper.scrape(categories=["Poetry"])


def test_details_add_upc_and_stock_and_count_failures(site_routes, clock):
    scraper, _ = make_scraper(site_routes, clock)
    rows, stats = scraper.scrape(categories=["Travel"], details=True)
    maps = rows[0]
    assert maps["upc"] == "a1b2c3d4e5f60708"
    assert maps["stock_count"] == 22
    assert maps["category"] == "Travel"
    # The other two product pages are not in the fake site (404): listing data is kept.
    assert stats.detail_pages == 1
    assert stats.failed_requests == 2
    assert rows[1]["upc"] is None and rows[1]["price_gbp"] == 1234.5


def test_failed_listing_page_is_counted_and_other_categories_continue(site_routes, clock):
    page2 = BASE + "catalogue/category/books/travel_2/page-2.html"
    site_routes[page2] = [make_response(page2, 503)]
    scraper, _ = make_scraper(site_routes, clock)
    rows, stats = scraper.scrape()
    assert stats.failed_requests == 1
    assert [r["title"] for r in rows][-1] == "Old Harbour"
