"""Shared test helpers: an offline fake HTTP session and a fake clock."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Union

import pytest
import requests

FIXTURES = Path(__file__).parent / "fixtures"
BASE = "https://books.toscrape.com/"


def fixture_bytes(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def make_response(url: str, status: int = 200, body: bytes = b"", headers=None) -> requests.Response:
    response = requests.Response()
    response.status_code = status
    response._content = body
    response.url = url
    response.headers.update(headers or {})
    response.encoding = "utf-8"
    return response


Reply = Union[requests.Response, Exception]


class FakeSession:
    """Stands in for requests.Session. Each URL maps to a list of replies that
    are returned in order (the last one repeats). Unknown URLs return 404."""

    def __init__(self, routes: Dict[str, List[Reply]]):
        self.routes = {url: list(replies) for url, replies in routes.items()}
        self.headers: Dict[str, str] = {}
        self.calls: List[str] = []
        self.allow_redirects: List[bool] = []

    def get(self, url, timeout=None, allow_redirects=True):
        self.calls.append(url)
        self.allow_redirects.append(allow_redirects)
        replies = self.routes.get(url)
        if not replies:
            return make_response(url, 404, b"not found")
        reply = replies.pop(0) if len(replies) > 1 else replies[0]
        if isinstance(reply, Exception):
            raise reply
        return reply


class FakeClock:
    """Monotonic clock that only moves when sleep() is called."""

    def __init__(self):
        self.now = 0.0
        self.sleeps: List[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(round(seconds, 3))
        self.now += seconds


def page(path: str, fixture: str) -> tuple:
    url = BASE + path
    return url, [make_response(url, 200, fixture_bytes(fixture))]


@pytest.fixture
def site_routes() -> Dict[str, List[Reply]]:
    """Routes for a tiny two-category shop built from the fixtures."""
    return dict(
        [
            (BASE + "robots.txt", [make_response(BASE + "robots.txt", 404, b"")]),
            page("", "home.html"),
            page("catalogue/category/books/travel_2/index.html", "travel_page1.html"),
            page("catalogue/category/books/travel_2/page-2.html", "travel_page2.html"),
            page("catalogue/category/books/historical-fiction_4/index.html", "historical_page1.html"),
            page("catalogue/maps-of-nowhere_10/index.html", "product_maps.html"),
        ]
    )


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()
