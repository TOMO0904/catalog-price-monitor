"""Walk the catalog: category list -> listing pages -> (optional) detail pages."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Iterable, List, Optional, Tuple

from . import config, parsers
from .fetcher import FetchError, PoliteFetcher

logger = logging.getLogger(__name__)


def utc_now_iso() -> str:
    """Current UTC time, e.g. '2026-11-27T07:40:12Z'."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass
class ScrapeStats:
    categories: int = 0
    listing_pages: int = 0
    detail_pages: int = 0
    products: int = 0
    failed_requests: int = 0
    skipped_items: int = 0
    duration_seconds: float = 0.0


class CatalogScraper:
    def __init__(
        self,
        fetcher: PoliteFetcher,
        base_url: str = config.BASE_URL,
        now: Callable[[], str] = utc_now_iso,
        timer: Callable[[], float] = time.monotonic,
    ) -> None:
        self.fetcher = fetcher
        self.base_url = base_url
        self._now = now
        self._timer = timer

    def list_categories(self) -> List[parsers.Category]:
        """Fetch the home page and return its category links (fatal on failure)."""
        response = self.fetcher.fetch(self.base_url)
        categories = parsers.parse_categories(response.content, response.url or self.base_url)
        if not categories:
            raise FetchError(f"no categories found on {self.base_url}; has the layout changed?")
        return categories

    def scrape(
        self,
        categories: Optional[Iterable[str]] = None,
        max_pages: Optional[int] = None,
        details: bool = False,
    ) -> Tuple[List[dict], ScrapeStats]:
        """Scrape the catalog.

        categories: category names to include (case-insensitive); None = all.
        max_pages:  maximum listing pages per category; None = all pages.
        details:    also open each product page (adds UPC and stock count).
        """
        started = self._timer()
        stats = ScrapeStats()
        selected = select_categories(self.list_categories(), categories)
        stats.categories = len(selected)

        rows: List[dict] = []
        seen_urls = set()
        for category in selected:
            for product in self._scrape_category(category, max_pages, stats):
                if product["product_url"] in seen_urls:
                    continue
                seen_urls.add(product["product_url"])
                rows.append(product)

        if details:
            for row in rows:
                self._add_details(row, stats)

        stats.products = len(rows)
        stats.duration_seconds = round(self._timer() - started, 1)
        return rows, stats

    # ----------------------------------------------------------------- private

    def _scrape_category(self, category, max_pages, stats) -> List[dict]:
        products: List[dict] = []
        url: Optional[str] = category.url
        pages = 0
        while url and (max_pages is None or pages < max_pages):
            try:
                response = self.fetcher.fetch(url)
            except FetchError as exc:
                stats.failed_requests += 1
                logger.error("Category %r: stopped at %s (%s)", category.name, url, exc)
                break
            pages += 1
            stats.listing_pages += 1
            page = parsers.parse_listing(response.content, response.url or url)
            stats.skipped_items += page.skipped
            scraped_at = self._now()
            for item in page.products:
                products.append(
                    {
                        "title": item["title"],
                        "category": category.name,
                        "price_gbp": item["price_gbp"],
                        "rating": item["rating"],
                        "availability": item["availability"],
                        "stock_count": None,
                        "upc": None,
                        "product_url": item["product_url"],
                        "scraped_at": scraped_at,
                    }
                )
            url = page.next_url
        logger.info("Category %r: %d product(s) from %d page(s)", category.name, len(products), pages)
        return products

    def _add_details(self, row: dict, stats: ScrapeStats) -> None:
        url = row["product_url"]
        try:
            response = self.fetcher.fetch(url)
            detail = parsers.parse_detail(response.content, response.url or url)
        except FetchError as exc:
            stats.failed_requests += 1
            logger.error("Detail page failed, keeping listing data: %s", exc)
            return
        except (AttributeError, ValueError) as exc:
            stats.skipped_items += 1
            logger.warning("Detail page could not be parsed, keeping listing data: %s", exc)
            return
        stats.detail_pages += 1
        for key in ("title", "price_gbp", "rating", "availability", "stock_count", "upc"):
            if detail.get(key) is not None:
                row[key] = detail[key]
        row["scraped_at"] = self._now()


def select_categories(
    available: List[parsers.Category], wanted: Optional[Iterable[str]]
) -> List[parsers.Category]:
    """Filter categories by name (case-insensitive). Unknown names raise ValueError."""
    if not wanted:
        return list(available)
    by_name = {c.name.casefold(): c for c in available}
    selected, unknown = [], []
    for name in wanted:
        match = by_name.get(name.strip().casefold())
        if match is None:
            unknown.append(name)
        elif match not in selected:
            selected.append(match)
    if unknown:
        raise ValueError(
            "unknown category name(s): "
            + ", ".join(unknown)
            + ". Run 'python -m price_monitor categories' to list them."
        )
    return selected
