"""HTML parsing for books.toscrape.com pages.

All functions take raw HTML (bytes or str) plus the URL it came from, so that
relative links can be resolved. Selectors are kept in one place to make it
easy to adapt the project to another site.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import List, Optional, Union
from urllib.parse import urljoin

from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

Html = Union[bytes, str]

RATING_WORDS = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}

# CSS selectors (site specific).
SEL_CATEGORY_LINKS = "div.side_categories ul li ul li a"
SEL_PRODUCT = "article.product_pod"
SEL_PRODUCT_LINK = "h3 a"
SEL_PRICE = "p.price_color"
SEL_RATING = "p.star-rating"
SEL_AVAILABILITY = "p.availability"
SEL_NEXT_PAGE = "ul.pager li.next a"
SEL_DETAIL_MAIN = "div.product_main"
SEL_DETAIL_TABLE_ROWS = "table.table-striped tr"
SEL_BREADCRUMB_LINKS = "ul.breadcrumb li a"


@dataclass
class Category:
    name: str
    url: str


@dataclass
class ListingPage:
    products: List[dict] = field(default_factory=list)
    next_url: Optional[str] = None
    skipped: int = 0


def _soup(html: Html) -> BeautifulSoup:
    return BeautifulSoup(html, "html.parser")


def _clean(text: str) -> str:
    return " ".join(text.split())


def parse_price(text: str) -> float:
    """'£51.77' -> 51.77. Also tolerates mis-decoded 'Â£51.77' and '1,234.50'."""
    match = re.search(r"\d+(?:\.\d+)?", text.replace(",", ""))
    if not match:
        raise ValueError(f"no price found in {text!r}")
    return round(float(match.group()), 2)


def parse_rating(classes: List[str]) -> Optional[int]:
    """['star-rating', 'Three'] -> 3. Returns None when no rating word is present."""
    for name in classes:
        if name in RATING_WORDS:
            return RATING_WORDS[name]
    return None


def parse_stock_count(text: str) -> Optional[int]:
    """'In stock (22 available)' -> 22. Returns None when no count is shown."""
    match = re.search(r"\((\d+)\s+available\)", text)
    return int(match.group(1)) if match else None


def normalize_availability(text: str) -> str:
    """'  In stock (22 available) ' -> 'In stock'."""
    return re.sub(r"\s*\(.*?\)\s*", " ", _clean(text)).strip()


def parse_categories(html: Html, page_url: str) -> List[Category]:
    soup = _soup(html)
    categories = []
    for link in soup.select(SEL_CATEGORY_LINKS):
        name = _clean(link.get_text())
        href = link.get("href")
        if name and href:
            categories.append(Category(name=name, url=urljoin(page_url, href)))
    return categories


def parse_listing(html: Html, page_url: str) -> ListingPage:
    """Parse one listing page: product cards and the link to the next page."""
    soup = _soup(html)
    page = ListingPage()
    for pod in soup.select(SEL_PRODUCT):
        try:
            link = pod.select_one(SEL_PRODUCT_LINK)
            title = link.get("title") or _clean(link.get_text())
            page.products.append(
                {
                    "title": title,
                    "price_gbp": parse_price(pod.select_one(SEL_PRICE).get_text()),
                    "rating": parse_rating(pod.select_one(SEL_RATING).get("class", [])),
                    "availability": normalize_availability(
                        pod.select_one(SEL_AVAILABILITY).get_text()
                    ),
                    "product_url": urljoin(page_url, link["href"]),
                }
            )
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            page.skipped += 1
            logger.warning("Skipped a product card on %s: %s", page_url, exc)
    next_link = soup.select_one(SEL_NEXT_PAGE)
    if next_link is not None and next_link.get("href"):
        page.next_url = urljoin(page_url, next_link["href"])
    return page


def parse_detail(html: Html, page_url: str) -> dict:
    """Parse a product detail page. Raises ValueError if the page is not a product."""
    soup = _soup(html)
    main = soup.select_one(SEL_DETAIL_MAIN)
    if main is None or main.select_one("h1") is None:
        raise ValueError(f"not a product page: {page_url}")

    table = {}
    for row in soup.select(SEL_DETAIL_TABLE_ROWS):
        th, td = row.select_one("th"), row.select_one("td")
        if th is not None and td is not None:
            table[_clean(th.get_text())] = _clean(td.get_text())

    availability_text = table.get("Availability") or main.select_one(SEL_AVAILABILITY).get_text()
    breadcrumbs = [_clean(a.get_text()) for a in soup.select(SEL_BREADCRUMB_LINKS)]
    rating_tag = main.select_one(SEL_RATING)

    return {
        "title": _clean(main.select_one("h1").get_text()),
        # Breadcrumb is Home > Books > <Category>.
        "category": breadcrumbs[2] if len(breadcrumbs) >= 3 else None,
        "price_gbp": parse_price(
            table.get("Price (incl. tax)") or main.select_one(SEL_PRICE).get_text()
        ),
        "rating": parse_rating(rating_tag.get("class", [])) if rating_tag else None,
        "availability": normalize_availability(availability_text),
        "stock_count": parse_stock_count(availability_text),
        "upc": table.get("UPC"),
        "product_url": page_url,
    }
