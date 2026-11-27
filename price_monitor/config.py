"""Default settings for the catalog price monitor."""

# The only site this demo is built for. books.toscrape.com is a public
# sandbox that states it exists for web scraping practice.
BASE_URL = "https://books.toscrape.com/"

# Generic User-Agent. Do not put personal names or e-mail addresses here.
USER_AGENT = "catalog-price-monitor-demo/1.0"

# Politeness settings.
MIN_DELAY_SECONDS = 1.0  # requests are never sent faster than this
DEFAULT_DELAY_SECONDS = 1.0
DEFAULT_TIMEOUT_SECONDS = 15.0
DEFAULT_MAX_RETRIES = 3
DEFAULT_BACKOFF_SECONDS = 2.0
MAX_BACKOFF_SECONDS = 60.0
MAX_REDIRECTS = 5  # redirects are followed only within BASE_URL's host

# Column order of a catalog snapshot (CSV / XLSX).
CATALOG_COLUMNS = [
    "title",
    "category",
    "price_gbp",
    "rating",
    "availability",
    "stock_count",
    "upc",
    "product_url",
    "scraped_at",
]

# Column order of the price change report.
CHANGE_COLUMNS = [
    "change_type",
    "title",
    "category",
    "previous_price_gbp",
    "current_price_gbp",
    "price_diff_gbp",
    "price_diff_pct",
    "product_url",
]

# Sort order of change types in the report.
CHANGE_TYPES = ["price_up", "price_down", "new", "removed"]

LOG_FILE_NAME = "price_monitor.log"
