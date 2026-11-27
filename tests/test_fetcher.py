import pytest
import requests

from price_monitor.fetcher import FetchError, PoliteFetcher, RobotsDisallowed
from tests.conftest import BASE, FakeSession, fixture_bytes, make_response

PAGE = BASE + "catalogue/page-1.html"
ROBOTS = BASE + "robots.txt"


def make_fetcher(routes, clock, **kwargs):
    session = FakeSession(routes)
    fetcher = PoliteFetcher(BASE, session=session, sleep=clock.sleep, clock=clock, **kwargs)
    return fetcher, session


def robots_404():
    return [make_response(ROBOTS, 404)]


def test_sets_generic_user_agent(clock):
    _, session = make_fetcher({ROBOTS: robots_404()}, clock)
    assert session.headers["User-Agent"] == "catalog-price-monitor-demo/1.0"


def test_retries_server_errors_with_backoff_then_succeeds(clock):
    routes = {
        ROBOTS: robots_404(),
        PAGE: [make_response(PAGE, 503), make_response(PAGE, 500), make_response(PAGE, 200, b"ok")],
    }
    fetcher, session = make_fetcher(routes, clock, backoff=2.0, max_retries=3)
    response = fetcher.fetch(PAGE)
    assert response.content == b"ok"
    assert session.calls == [ROBOTS, PAGE, PAGE, PAGE]
    assert fetcher.retry_count == 2
    # 1 s polite delay after robots.txt, then backoff 2 s and 4 s.
    assert clock.sleeps == [1.0, 2.0, 4.0]


def test_retries_timeouts_and_gives_up_after_limit(clock):
    routes = {ROBOTS: robots_404(), PAGE: [requests.Timeout("slow")]}
    fetcher, session = make_fetcher(routes, clock, max_retries=2)
    with pytest.raises(FetchError, match="after 3 attempt"):
        fetcher.fetch(PAGE)
    assert session.calls.count(PAGE) == 3


def test_honours_retry_after_header(clock):
    routes = {
        ROBOTS: robots_404(),
        PAGE: [make_response(PAGE, 429, headers={"Retry-After": "7"}), make_response(PAGE, 200)],
    }
    fetcher, _ = make_fetcher(routes, clock, backoff=2.0)
    fetcher.fetch(PAGE)
    assert 7.0 in clock.sleeps


def test_does_not_retry_404(clock):
    routes = {ROBOTS: robots_404(), PAGE: [make_response(PAGE, 404)]}
    fetcher, session = make_fetcher(routes, clock)
    with pytest.raises(FetchError, match="HTTP 404"):
        fetcher.fetch(PAGE)
    assert session.calls.count(PAGE) == 1


def test_waits_between_requests(clock):
    other = BASE + "catalogue/page-2.html"
    routes = {ROBOTS: robots_404(), PAGE: [make_response(PAGE)], other: [make_response(other)]}
    fetcher, _ = make_fetcher(routes, clock, delay=1.5)
    fetcher.fetch(PAGE)
    fetcher.fetch(other)
    assert clock.sleeps == [1.5, 1.5]


def test_delay_below_one_second_is_rejected():
    with pytest.raises(ValueError):
        PoliteFetcher(BASE, delay=0.2, session=FakeSession({}))


def test_robots_disallow_blocks_without_requesting_page(clock):
    rules = fixture_bytes("robots_disallow_catalogue.txt")
    routes = {ROBOTS: [make_response(ROBOTS, 200, rules)], PAGE: [make_response(PAGE)]}
    fetcher, session = make_fetcher(routes, clock)
    with pytest.raises(RobotsDisallowed):
        fetcher.fetch(PAGE)
    assert PAGE not in session.calls
    # Pages outside the disallowed path are still allowed.
    assert fetcher.robots().can_fetch(fetcher.user_agent, BASE + "index.html")


def test_robots_forbidden_blocks_everything(clock):
    routes = {ROBOTS: [make_response(ROBOTS, 403)], PAGE: [make_response(PAGE)]}
    fetcher, session = make_fetcher(routes, clock)
    with pytest.raises(RobotsDisallowed):
        fetcher.fetch(PAGE)
    assert session.calls == [ROBOTS]


def test_robots_crawl_delay_raises_delay(clock):
    rules = b"User-agent: *\nCrawl-delay: 5\n"
    routes = {ROBOTS: [make_response(ROBOTS, 200, rules)], PAGE: [make_response(PAGE)]}
    fetcher, _ = make_fetcher(routes, clock)
    fetcher.fetch(PAGE)
    assert fetcher.delay == 5.0
    assert clock.sleeps == [5.0]


def test_refuses_other_hosts(clock):
    fetcher, session = make_fetcher({ROBOTS: robots_404()}, clock)
    with pytest.raises(FetchError, match="outside"):
        fetcher.fetch("https://example.com/")
    assert session.calls == []


def test_follows_same_host_redirect_itself(clock):
    moved = BASE + "catalogue/page-1-moved.html"
    routes = {
        ROBOTS: robots_404(),
        PAGE: [make_response(PAGE, 301, headers={"Location": "/catalogue/page-1-moved.html"})],
        moved: [make_response(moved, 200, b"moved")],
    }
    fetcher, session = make_fetcher(routes, clock)
    response = fetcher.fetch(PAGE)
    assert response.content == b"moved"
    assert response.url == moved
    assert session.calls == [ROBOTS, PAGE, moved]
    # requests never follows redirects on its own; each hop is checked here.
    assert session.allow_redirects == [False, False, False]
    # The polite delay also applies to the redirect hop.
    assert clock.sleeps == [1.0, 1.0]


def test_does_not_follow_redirect_to_other_host(clock):
    elsewhere = "https://example.com/catalogue/page-1.html"
    routes = {
        ROBOTS: robots_404(),
        PAGE: [make_response(PAGE, 302, headers={"Location": elsewhere})],
    }
    fetcher, session = make_fetcher(routes, clock)
    with pytest.raises(FetchError, match="redirect outside"):
        fetcher.fetch(PAGE)
    assert elsewhere not in session.calls
    assert session.calls == [ROBOTS, PAGE]


def test_does_not_follow_redirect_disallowed_by_robots(clock):
    start = BASE + "old-link.html"
    rules = fixture_bytes("robots_disallow_catalogue.txt")
    routes = {
        ROBOTS: [make_response(ROBOTS, 200, rules)],
        start: [make_response(start, 301, headers={"Location": PAGE})],
        PAGE: [make_response(PAGE)],
    }
    fetcher, session = make_fetcher(routes, clock)
    with pytest.raises(RobotsDisallowed, match="redirect target"):
        fetcher.fetch(start)
    assert PAGE not in session.calls


def test_stops_after_redirect_limit(clock):
    other = BASE + "catalogue/page-2.html"
    routes = {
        ROBOTS: robots_404(),
        PAGE: [make_response(PAGE, 302, headers={"Location": other})],
        other: [make_response(other, 302, headers={"Location": PAGE})],
    }
    fetcher, session = make_fetcher(routes, clock)
    with pytest.raises(FetchError, match="too many redirects"):
        fetcher.fetch(PAGE)
    # 1 original request + MAX_REDIRECTS (5) followed hops.
    assert len(session.calls) - 1 == 6
