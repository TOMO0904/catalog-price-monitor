# catalog-price-monitor

Scrape a competitor-style product catalog into a spreadsheet, and get a report of
what changed since the last run: price increases, price decreases, new products and
products that disappeared.

This is a portfolio demo. It runs against [books.toscrape.com](https://books.toscrape.com),
a public sandbox that exists for scraping practice (see [Responsible scraping](#responsible-scraping)).

[日本語版 README](README.ja.md)

## Problem

A small retailer wants to keep an eye on another shop's catalog: product name, price,
stock and rating, in a sheet they can open in Excel or Google Sheets. Checking pages by
hand every week is slow, and the useful part is not the full list but the difference:
*what got more expensive, what got cheaper, what is new, what is gone.*

## What it does

- **Scrape** the catalog: category list → every listing page in each category (follows
  "next" links) → optionally each product page (`--details`).
- **Fields:** `title`, `category`, `price_gbp` (number), `rating` (1–5), `availability`,
  `stock_count`, `upc`, `product_url`, `scraped_at` (UTC).
  `stock_count` and `upc` are only on product pages, so they are filled with `--details`.
- **Export** to CSV (UTF-8 with BOM, opens cleanly in Excel and Google Sheets) and XLSX
  (bold frozen header, filter, fitted column widths, prices stored as numbers with a £ format).
  Text cells that a spreadsheet would run as a formula (starting with `=`, `+`, `-`, `@`,
  tab or carriage return, and not a plain number) get a leading `'`; numeric columns stay numeric.
- **Compare** two snapshots and write `price_changes.csv` / `.xlsx` with
  `new`, `removed`, `price_up`, `price_down`, old and new price, difference in £ and %.
- **Behave politely:** reads robots.txt, one request at a time, at least 1 second between
  requests, timeouts, limited retries with growing pauses, generic User-Agent.
- **Summary** of every run (counts, failures, duration) on screen and in `price_monitor.log`.

## Quick start

Requires Python 3.10–3.13. Developed and tested on Python 3.13 (Windows 11).
Run these in the project folder.

**Windows (PowerShell)**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m price_monitor scrape --categories "Travel,Poetry" --output output --name current
.\.venv\Scripts\python.exe -m price_monitor compare --previous sample_data/previous_snapshot_travel_poetry.csv --current output/current.csv --output output
```

(No `py` launcher? Use `python -m venv .venv` for the first line.)

**macOS / Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest
python -m price_monitor scrape --categories "Travel,Poetry" --output output --name current
python -m price_monitor compare --previous sample_data/previous_snapshot_travel_poetry.csv --current output/current.csv --output output
```

The scrape step sends 4 requests (robots.txt, home page, 2 category pages) and takes
about 5 seconds. You get `output/current.csv`, `output/current.xlsx`,
`output/price_changes.csv`, `output/price_changes.xlsx` and `output/price_monitor.log`.

More examples:

```bash
python -m price_monitor categories                       # list category names
python -m price_monitor scrape --output output           # whole catalog, listing pages only (~80 pages, ~2 min)
python -m price_monitor scrape --categories "Mystery" --max-pages 1 --details --output output
```

## Sample output

Everything in [`sample_output/`](sample_output) was produced by real runs on 2026-11-27.

**Data source:** sample data was collected from books.toscrape.com, a public sandbox for
scraping practice. Titles and categories are as listed on the site; prices and ratings
were randomly assigned by the site (as its home page states) and have no real meaning.


| File | Command | Result |
| --- | --- | --- |
| `books_all_listing.csv` / `.xlsx` | `scrape --output sample_output --name books_all_listing` | 1,000 products, 50 categories, 80 listing pages, 82 requests, 0 failures, 117.0 s |
| `books_details_travel_poetry.csv` / `.xlsx` | `scrape --categories "Travel,Poetry" --details --output sample_output --name books_details_travel_poetry` | 30 products, 2 listing + 30 product pages, 34 requests, 0 failures, 45.4 s |
| `price_changes.csv` / `.xlsx` | `compare --previous sample_data/previous_snapshot_travel_poetry.csv --current sample_output/books_details_travel_poetry.csv --output sample_output` | 2 price_up, 2 price_down, 2 new, 1 removed, 24 unchanged |
| `price_monitor.log` | log of the runs above | |

First rows of `books_details_travel_poetry.csv` (URL shortened here):

| title | category | price_gbp | rating | availability | stock_count | upc | product_url | scraped_at |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| It's Only the Himalayas | Travel | 45.17 | 2 | In stock | 19 | a22124811bfa8350 | …/its-only-the-himalayas_981/index.html | 2026-11-27T07:42:06Z |
| Full Moon over Noah’s Ark: An Odyssey to Mount Ararat and Beyond | Travel | 49.43 | 4 | In stock | 15 | ce60436f52c5ee68 | …/full-moon-over-noahs-ark-…_811/index.html | 2026-11-27T07:42:07Z |
| See America: A Celebration of Our National Parks & Treasured Sites | Travel | 48.87 | 3 | In stock | 14 | f9705c362f070608 | …/see-america-…_732/index.html | 2026-11-27T07:42:08Z |

`price_changes.csv`:

| change_type | title | category | previous_price_gbp | current_price_gbp | price_diff_gbp | price_diff_pct |
| --- | --- | --- | --- | --- | --- | --- |
| price_up | A Light in the Attic | Poetry | 46.52 | 51.77 | 5.25 | 11.3 |
| price_up | It's Only the Himalayas | Travel | 42.17 | 45.17 | 3.0 | 7.1 |
| price_down | Olio | Poetry | 25.98 | 23.88 | -2.1 | -8.1 |
| price_down | The Great Railway Bazaar | Travel | 35.04 | 30.54 | -4.5 | -12.8 |
| new | Booked | Poetry | | 17.49 | | |
| new | Under the Tuscan Sun | Travel | | 37.33 | | |
| removed | Discontinued Demo Title (invented for the demo) | Poetry | 19.99 | | | |

**About the "previous" snapshot:** the sandbox never changes its prices, so two real
scrapes would always show no changes. `sample_data/previous_snapshot_travel_poetry.csv`
is therefore a real scrape that was **edited on purpose** by
[`scripts/make_demo_previous_snapshot.py`](scripts/make_demo_previous_snapshot.py)
(4 prices changed, 2 rows removed, 1 invented row added, dates set one week back).
The current side of the comparison is real data.

## Project structure

```
catalog-price-monitor/
├── price_monitor/
│   ├── __main__.py      # python -m price_monitor
│   ├── cli.py           # scrape / compare / categories commands, logging, run summary
│   ├── config.py        # base URL, User-Agent, delay, timeout, retry and column settings
│   ├── fetcher.py       # robots.txt check, delay between requests, timeout, retries
│   ├── parsers.py       # BeautifulSoup selectors for category, listing and product pages
│   ├── scraper.py       # walks categories -> pages -> (optional) product pages
│   ├── export.py        # CSV (UTF-8 BOM) and formatted XLSX
│   └── compare.py       # snapshot diff: new / removed / price_up / price_down
├── tests/               # pytest, offline; fixtures/ holds small hand-written HTML
├── sample_data/         # edited "previous" snapshot for the compare demo
├── sample_output/       # real output from the runs listed above
├── scripts/             # helper that builds the edited demo snapshot
├── .github/workflows/ci.yml
├── pytest.ini           # pytest settings
├── requirements.txt     # runtime dependencies (pinned)
└── requirements-dev.txt # + pytest
```

## Configuration

Command line options (`python -m price_monitor <command> --help` shows them all):

| Option | Commands | Default | Meaning |
| --- | --- | --- | --- |
| `--output` | scrape, compare | `output` | Output folder (created if missing) |
| `--name` | scrape | `catalog_<UTC timestamp>` | File name without extension |
| `--categories` | scrape | all | Comma-separated category names, case-insensitive |
| `--max-pages` | scrape | all | Maximum listing pages **per category** |
| `--details` | scrape | off | Also open every product page (adds `upc`, `stock_count`; 1 extra request per product) |
| `--delay` | scrape, categories | `1.0` | Seconds between requests; values below 1 are rejected. A larger robots.txt `Crawl-delay` wins |
| `--timeout` | scrape, categories | `15` | Request timeout in seconds |
| `--retries` | scrape, categories | `3` | Extra attempts for timeouts, connection errors, 429 and 5xx (pauses 2 s, 4 s, 8 s; `Retry-After` is honoured, max 60 s) |
| `--previous`, `--current` | compare | required | Snapshots to compare (CSV or XLSX from `scrape`) |
| `--log-level` | all (before the command) | `INFO` | `DEBUG`, `INFO`, `WARNING` or `ERROR` |

Fixed settings such as the base URL and User-Agent live in `price_monitor/config.py`.

Exit codes of `scrape`: `0` success, `2` finished but some requests failed or some items
could not be parsed (files are still written; details in the log), `1` nothing scraped or
aborted. This makes it easy to alert from a scheduler (cron, Windows Task Scheduler).

Products are matched between snapshots by `product_url`.

## Tests

```bash
python -m pytest
```

66 tests, no network access: a fake HTTP session serves small hand-written HTML files in
`tests/fixtures/` that copy only the structure (class names, links) of the target site.
They cover price / rating / stock parsing (including `Â£` mis-encoding and thousands
separators), pagination, category filtering, `--max-pages`, detail merging, retries and
backoff, `Retry-After`, the delay between requests, robots.txt disallow / 403 / Crawl-delay,
refusing other hosts, redirects (followed on the same host only, robots.txt checked, limited
in number), CSV encoding and quoting, formula neutralization, XLSX formatting, a clear error
when an output file is locked, and all four change types.

CI (`.github/workflows/ci.yml`) runs the same tests on Ubuntu with Python 3.10, 3.11, 3.12
and 3.13.
CI never contacts the target site.

## Responsible scraping

What was checked before scraping, on **2026-11-27 (07:32 UTC)**:

- The home page of books.toscrape.com shows: *"Warning! This is a demo website for web
  scraping purposes. Prices and ratings here were randomly assigned and have no real meaning."*
- `https://books.toscrape.com/robots.txt` returned **HTTP 404** (no robots.txt published).
  Under RFC 9309 and Python's `urllib.robotparser`, a 4xx response means no crawling
  restrictions. No `Crawl-delay` is set.

How the tool behaves:

- robots.txt is fetched first and checked (with `urllib.robotparser`) before every page.
  If robots.txt returns 401/403/5xx or cannot be reached, nothing is fetched.
- One request at a time, never in parallel, at least 1 second apart.
- Timeouts and a small, capped number of retries with growing pauses.
- Generic User-Agent `catalog-price-monitor-demo/1.0`, no personal data.
- Only URLs on the configured host are fetched. Redirects are not followed automatically:
  a redirect is followed (at most 5 in a row) only if the target is on the same host and
  allowed by robots.txt; otherwise the page is not fetched and is counted as a failure.
- Product pages are opened only with `--details`. The sample above did this for 2
  categories (30 pages), not for the whole catalog.

**Before using this on any other site,** read that site's terms of use and robots.txt,
make sure you are allowed to collect the data, keep the delay at 1 second or more,
scrape only what you need, and prefer an official API or data feed if the site has one.

## Limitations

- The parsers are written for the books.toscrape.com page layout. Another site needs new
  selectors (see below). If the layout changes, cards that cannot be parsed are skipped
  and counted as "skipped items" instead of stopping the run.
- Pages that need JavaScript to show products are not supported (no headless browser).
- Google Sheets upload is not included (it needs Google credentials). The CSV imports into
  Google Sheets as is (File → Import).
- `rating`, `availability` and prices on the sandbox are random and do not change between runs.
- Products are matched by URL. If a site changes product URLs, those products appear as
  removed + new.
- No scheduler is included; run it from cron or Windows Task Scheduler.
- If an output file is open in Excel, Windows does not allow it to be overwritten: the
  command stops with a one-line message and exit code `1`. Close the file and run it again.
- Windows: if the project sits in a very deep folder, the path length limit can make some
  libraries fail to load inside `.venv`. Keep the project in a short path such as
  `C:\work\catalog-price-monitor`.

## Adapting this to your site

1. Check the site's terms and robots.txt (see above).
2. Set `BASE_URL` in `price_monitor/config.py`.
3. Update the CSS selectors at the top of `price_monitor/parsers.py`
   (`SEL_CATEGORY_LINKS`, `SEL_PRODUCT`, `SEL_PRICE`, `SEL_NEXT_PAGE`, …) and, if needed,
   `parse_price` for the currency format.
4. Save a small hand-made HTML example of the new pages in `tests/fixtures/` and update the
   parser tests.
5. Run a small scrape with `--categories` / `--max-pages` and compare a few rows with the site.

Possible extensions: upload to Google Sheets with a service account (`gspread`), e-mail or
Slack alert when `price_changes.csv` is not empty, store snapshots in SQLite for history
charts, match products by SKU/UPC instead of URL.

## License

MIT, see [LICENSE](LICENSE).
