"""Build the edited "previous" snapshot used to demonstrate the compare command.

books.toscrape.com never changes its prices, so comparing two real scrapes
always shows "no changes". This script takes a real scrape and edits a few
rows on purpose so that every change type appears in the demo:

* 2 prices lowered in the old snapshot  -> reported as price_up
* 2 prices raised in the old snapshot   -> reported as price_down
* 2 products removed from the old one   -> reported as new
* 1 invented product added to the old   -> reported as removed

Usage:
    python scripts/make_demo_previous_snapshot.py \
        sample_output/books_details_travel_poetry.csv \
        sample_data/previous_snapshot_travel_poetry.csv
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from price_monitor.export import catalog_dataframe, write_csv  # noqa: E402

PREVIOUS_SCRAPED_AT = "2026-11-20T07:00:00Z"  # pretend it was taken a week earlier

CHEAPER_BEFORE = {"It's Only the Himalayas": -3.00, "A Light in the Attic": -5.25}
DEARER_BEFORE = {"The Great Railway Bazaar": 4.50, "Olio": 2.10}
MISSING_BEFORE = ["Booked", "Under the Tuscan Sun"]
INVENTED_ROW = {
    "title": "Discontinued Demo Title (invented for the demo)",
    "category": "Poetry",
    "price_gbp": 19.99,
    "rating": 3,
    "availability": "In stock",
    "stock_count": 2,
    "upc": "0000000000000000",
    "product_url": "https://books.toscrape.com/catalogue/discontinued-demo-title_0/index.html",
    "scraped_at": PREVIOUS_SCRAPED_AT,
}


def main(source: str, target: str) -> None:
    df = pd.read_csv(source, encoding="utf-8-sig")
    for title, delta in {**CHEAPER_BEFORE, **DEARER_BEFORE}.items():
        mask = df["title"] == title
        if mask.sum() != 1:
            raise SystemExit(f"expected exactly one row titled {title!r}")
        df.loc[mask, "price_gbp"] = (df.loc[mask, "price_gbp"] + delta).round(2)
    df = df[~df["title"].isin(MISSING_BEFORE)]
    df["scraped_at"] = PREVIOUS_SCRAPED_AT
    rows = df.to_dict("records") + [INVENTED_ROW]
    write_csv(catalog_dataframe(rows), Path(target))
    print(f"wrote {target} ({len(rows)} rows)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2])
