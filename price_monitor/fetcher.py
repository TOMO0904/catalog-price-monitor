"""Polite HTTP fetching: robots.txt, fixed delay, timeout and limited retries."""

from __future__ import annotations

import logging
import time
from typing import Callable, Optional
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests

from . import config

logger = logging.getLogger(__name__)

# Status codes that are worth retrying after a pause.
RETRY_STATUS_CODES = {429, 500, 502, 503, 504}
# Redirects are followed by hand so every hop can be checked.
REDIRECT_STATUS_CODES = {301, 302, 303, 307, 308}


class FetchError(Exception):
    """A page could not be fetched (after retries, or with a non-retryable status)."""


class RobotsDisallowed(FetchError):
    """robots.txt does not allow this URL for our User-Agent."""


class PoliteFetcher:
    """Fetch pages from one site, one request at a time.

    * Checks robots.txt (via ``urllib.robotparser``) before every page.
    * Waits at least ``delay`` seconds between any two requests
      (a larger ``Crawl-delay`` in robots.txt wins).
    * Retries timeouts, connection errors, 429 and 5xx with exponential backoff,
      up to ``max_retries`` extra attempts.
    * Refuses URLs on other hosts, so a bad link cannot send it elsewhere.
    * Follows redirects itself (at most ``config.MAX_REDIRECTS``), and only to
      the same host and only when robots.txt allows the target.
    """

    def __init__(
        self,
        base_url: str = config.BASE_URL,
        *,
        user_agent: str = config.USER_AGENT,
        delay: float = config.DEFAULT_DELAY_SECONDS,
        timeout: float = config.DEFAULT_TIMEOUT_SECONDS,
        max_retries: int = config.DEFAULT_MAX_RETRIES,
        backoff: float = config.DEFAULT_BACKOFF_SECONDS,
        session: Optional[requests.Session] = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if delay < config.MIN_DELAY_SECONDS:
            raise ValueError(
                f"delay must be at least {config.MIN_DELAY_SECONDS} second(s), got {delay}"
            )
        if max_retries < 0:
            raise ValueError("max_retries must be 0 or more")
        parsed = urlparse(base_url)
        self.scheme = parsed.scheme
        self.host = parsed.netloc
        self.user_agent = user_agent
        self.delay = float(delay)
        self.timeout = float(timeout)
        self.max_retries = int(max_retries)
        self.backoff = float(backoff)
        self.session = session if session is not None else requests.Session()
        self.session.headers["User-Agent"] = user_agent
        self._sleep = sleep
        self._clock = clock
        self._last_request_at: Optional[float] = None
        self._robots: Optional[RobotFileParser] = None
        self.request_count = 0
        self.retry_count = 0

    # ------------------------------------------------------------------ public

    def fetch(self, url: str) -> requests.Response:
        """Return the response for ``url`` or raise ``FetchError``."""
        if urlparse(url).netloc != self.host:
            raise FetchError(f"refusing to fetch a URL outside {self.host}: {url}")
        robots = self.robots()
        if not robots.can_fetch(self.user_agent, url):
            raise RobotsDisallowed(f"robots.txt disallows {url}")
        response = self._get(url, check_robots=True)
        if response.status_code >= 400:
            raise FetchError(f"HTTP {response.status_code} for {url}")
        return response

    def robots(self) -> RobotFileParser:
        """Load robots.txt once and return the parser."""
        if self._robots is None:
            self._robots = self._load_robots()
        return self._robots

    # ----------------------------------------------------------------- private

    def _load_robots(self) -> RobotFileParser:
        robots_url = f"{self.scheme}://{self.host}/robots.txt"
        parser = RobotFileParser(robots_url)
        try:
            response = self._get(robots_url, check_robots=False)
        except FetchError as exc:
            # Unreachable robots.txt: be conservative and fetch nothing.
            logger.error("robots.txt could not be read (%s); nothing will be fetched", exc)
            parser.disallow_all = True
            return parser

        status = response.status_code
        if status == 200:
            parser.parse(response.text.splitlines())
            logger.info("robots.txt found at %s and applied", robots_url)
        elif status in (401, 403):
            parser.disallow_all = True
            logger.error("robots.txt returned HTTP %s; nothing will be fetched", status)
        elif 400 <= status < 500:
            # Same rule as urllib.robotparser.read(): a missing robots.txt
            # (e.g. 404) means the site sets no crawling restrictions.
            parser.allow_all = True
            logger.info("robots.txt returned HTTP %s (no restrictions published)", status)
        else:
            parser.disallow_all = True
            logger.error("robots.txt returned HTTP %s; nothing will be fetched", status)

        crawl_delay = parser.crawl_delay(self.user_agent)
        if crawl_delay is not None and float(crawl_delay) > self.delay:
            logger.info("Using Crawl-delay %s s from robots.txt", crawl_delay)
            self.delay = float(crawl_delay)
        return parser

    def _get(self, url: str, *, check_robots: bool) -> requests.Response:
        """GET ``url`` and follow redirects that stay on the configured host."""
        current = url
        for _ in range(config.MAX_REDIRECTS + 1):
            response = self._request(current)
            if response.status_code not in REDIRECT_STATUS_CODES:
                return response
            location = response.headers.get("Location")
            if not location:
                raise FetchError(
                    f"HTTP {response.status_code} without a Location header for {current}"
                )
            target = urljoin(current, location)
            if urlparse(target).netloc != self.host:
                raise FetchError(
                    f"refusing to follow a redirect outside {self.host}: {current} -> {target}"
                )
            if check_robots and not self.robots().can_fetch(self.user_agent, target):
                raise RobotsDisallowed(f"robots.txt disallows redirect target {target}")
            logger.info("Following redirect %s -> %s", current, target)
            current = target
        raise FetchError(f"too many redirects (more than {config.MAX_REDIRECTS}) from {url}")

    def _wait_for_turn(self) -> None:
        if self._last_request_at is None:
            return
        remaining = self.delay - (self._clock() - self._last_request_at)
        if remaining > 0:
            self._sleep(remaining)

    def _request(self, url: str) -> requests.Response:
        attempts = self.max_retries + 1
        for attempt in range(1, attempts + 1):
            self._wait_for_turn()
            response: Optional[requests.Response] = None
            try:
                response = self.session.get(url, timeout=self.timeout, allow_redirects=False)
                reason = f"HTTP {response.status_code}"
            except requests.RequestException as exc:
                reason = f"{type(exc).__name__}: {exc}"
            finally:
                self._last_request_at = self._clock()
                self.request_count += 1

            if response is not None and response.status_code not in RETRY_STATUS_CODES:
                logger.debug("GET %s -> %s", url, response.status_code)
                return response

            if attempt == attempts:
                raise FetchError(f"giving up on {url} after {attempts} attempt(s): {reason}")

            wait = min(self.backoff * (2 ** (attempt - 1)), config.MAX_BACKOFF_SECONDS)
            retry_after = _retry_after_seconds(response)
            if retry_after is not None:
                wait = min(max(wait, retry_after), config.MAX_BACKOFF_SECONDS)
            self.retry_count += 1
            logger.warning(
                "GET %s failed (%s); retry %d/%d in %.1f s",
                url, reason, attempt, self.max_retries, wait,
            )
            self._sleep(wait)
        raise AssertionError("unreachable")  # pragma: no cover


def _retry_after_seconds(response: Optional[requests.Response]) -> Optional[float]:
    if response is None:
        return None
    value = response.headers.get("Retry-After")
    if value is None:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        return None  # HTTP-date form is not used by our target; ignore it
