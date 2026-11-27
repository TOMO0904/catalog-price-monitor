"""Command line interface: scrape, compare, categories."""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from . import __version__, config
from .compare import compare_snapshots, load_snapshot, summarize
from .export import catalog_dataframe, write_catalog, write_csv, write_xlsx
from .fetcher import FetchError, PoliteFetcher
from .scraper import CatalogScraper

logger = logging.getLogger("price_monitor")

EXIT_OK = 0
EXIT_PARTIAL = 2  # finished, but some requests failed
EXIT_ERROR = 1


def _delay(value: str) -> float:
    number = float(value)
    if number < config.MIN_DELAY_SECONDS:
        raise argparse.ArgumentTypeError(
            f"must be at least {config.MIN_DELAY_SECONDS} second(s)"
        )
    return number


def _positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return number


def _non_negative_int(value: str) -> int:
    number = int(value)
    if number < 0:
        raise argparse.ArgumentTypeError("must be 0 or more")
    return number


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m price_monitor",
        description="Scrape a product catalog to CSV/XLSX and report price changes.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"]
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def add_polite_options(p: argparse.ArgumentParser) -> None:
        p.add_argument("--delay", type=_delay, default=config.DEFAULT_DELAY_SECONDS,
                       help="seconds between requests (minimum 1, default %(default)s)")
        p.add_argument("--timeout", type=float, default=config.DEFAULT_TIMEOUT_SECONDS,
                       help="request timeout in seconds (default %(default)s)")
        p.add_argument("--retries", type=_non_negative_int, default=config.DEFAULT_MAX_RETRIES,
                       help="extra attempts after a failed request (default %(default)s)")

    scrape = sub.add_parser("scrape", help="scrape the catalog and write CSV + XLSX")
    scrape.add_argument("--output", type=Path, default=Path("output"),
                        help="output folder (default: output)")
    scrape.add_argument("--name", default=None,
                        help="file name without extension (default: catalog_<UTC timestamp>)")
    scrape.add_argument("--categories", default=None,
                        help='comma-separated category names, e.g. "Travel,Poetry" (default: all)')
    scrape.add_argument("--max-pages", type=_positive_int, default=None,
                        help="maximum listing pages per category (default: all)")
    scrape.add_argument("--details", action="store_true",
                        help="also open every product page (adds UPC and stock count)")
    add_polite_options(scrape)

    compare = sub.add_parser("compare", help="compare two snapshots and write price_changes")
    compare.add_argument("--previous", type=Path, required=True, help="older snapshot (CSV/XLSX)")
    compare.add_argument("--current", type=Path, required=True, help="newer snapshot (CSV/XLSX)")
    compare.add_argument("--output", type=Path, default=Path("output"),
                         help="output folder (default: output)")

    categories = sub.add_parser("categories", help="list the category names on the site")
    add_polite_options(categories)
    return parser


def setup_logging(level: str, log_dir: Optional[Path]) -> None:
    root = logging.getLogger("price_monitor")
    root.setLevel(level)
    root.handlers.clear()
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S")
    console = logging.StreamHandler(sys.stderr)
    console.setFormatter(formatter)
    # The summary is printed to stdout; keep it out of the console log.
    console.addFilter(lambda record: not getattr(record, "file_only", False))
    root.addHandler(console)
    if log_dir is not None:
        log_dir.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_dir / config.LOG_FILE_NAME, encoding="utf-8")
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)


def _make_fetcher(args: argparse.Namespace) -> PoliteFetcher:
    return PoliteFetcher(
        config.BASE_URL, delay=args.delay, timeout=args.timeout, max_retries=args.retries
    )


def _report(lines: List[str]) -> None:
    """Print the run summary to stdout and to the log file."""
    for line in lines:
        print(line)
        logger.info(line, extra={"file_only": True})


def _report_locked_file(exc: PermissionError) -> None:
    """One clear line instead of a traceback, e.g. when the file is open in Excel."""
    target = exc.filename or "the output file"
    logger.error(
        "Cannot write %s: permission denied. If it is open in Excel or another program, "
        "close it and run the command again.", target,
    )


def cmd_scrape(args: argparse.Namespace) -> int:
    wanted = [c for c in (args.categories or "").split(",") if c.strip()] or None
    name = args.name or "catalog_" + datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    fetcher = _make_fetcher(args)
    scraper = CatalogScraper(fetcher)
    logger.info(
        "Scrape started: categories=%s max_pages=%s details=%s delay=%ss",
        ",".join(wanted) if wanted else "all", args.max_pages or "all", args.details, fetcher.delay,
    )
    try:
        rows, stats = scraper.scrape(categories=wanted, max_pages=args.max_pages, details=args.details)
    except (FetchError, ValueError) as exc:
        logger.error("Scrape aborted: %s", exc)
        return EXIT_ERROR

    try:
        csv_path, xlsx_path = write_catalog(catalog_dataframe(rows), args.output, name)
    except PermissionError as exc:
        _report_locked_file(exc)
        return EXIT_ERROR
    _report(
        [
            "Scrape summary",
            f"  categories:      {stats.categories}",
            f"  listing pages:   {stats.listing_pages}",
            f"  detail pages:    {stats.detail_pages}",
            f"  products:        {stats.products}",
            f"  failed requests: {stats.failed_requests}",
            f"  skipped items:   {stats.skipped_items}",
            f"  HTTP requests:   {fetcher.request_count} (retries: {fetcher.retry_count})",
            f"  duration:        {stats.duration_seconds:.1f} s",
            f"  CSV:             {csv_path}",
            f"  XLSX:            {xlsx_path}",
        ]
    )
    if stats.products == 0:
        return EXIT_ERROR
    return EXIT_PARTIAL if stats.failed_requests or stats.skipped_items else EXIT_OK


def cmd_compare(args: argparse.Namespace) -> int:
    try:
        previous = load_snapshot(args.previous)
        current = load_snapshot(args.current)
    except (OSError, ValueError) as exc:
        logger.error("Compare aborted: %s", exc)
        return EXIT_ERROR
    report = compare_snapshots(previous, current)
    counts = summarize(report, previous, current)
    try:
        csv_path = write_csv(report, args.output / "price_changes.csv")
        xlsx_path = write_xlsx(
            report, args.output / "price_changes.xlsx", "price_changes",
            money_columns=["previous_price_gbp", "current_price_gbp", "price_diff_gbp"],
            number_formats={"price_diff_pct": '0.0"%"'},
        )
    except PermissionError as exc:
        _report_locked_file(exc)
        return EXIT_ERROR
    _report(
        [
            "Compare summary",
            f"  previous rows: {counts['previous_rows']} ({args.previous})",
            f"  current rows:  {counts['current_rows']} ({args.current})",
            f"  price_up:      {counts['price_up']}",
            f"  price_down:    {counts['price_down']}",
            f"  new:           {counts['new']}",
            f"  removed:       {counts['removed']}",
            f"  unchanged:     {counts['unchanged']}",
            f"  CSV:           {csv_path}",
            f"  XLSX:          {xlsx_path}",
        ]
    )
    return EXIT_OK


def cmd_categories(args: argparse.Namespace) -> int:
    try:
        categories = CatalogScraper(_make_fetcher(args)).list_categories()
    except FetchError as exc:
        logger.error("Could not list categories: %s", exc)
        return EXIT_ERROR
    for category in categories:
        print(category.name)
    return EXIT_OK


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    setup_logging(args.log_level, getattr(args, "output", None))
    handlers = {"scrape": cmd_scrape, "compare": cmd_compare, "categories": cmd_categories}
    return handlers[args.command](args)
