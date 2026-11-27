"""Compare two catalog snapshots and classify the differences."""

from __future__ import annotations

from pathlib import Path
from typing import Dict

import pandas as pd

from . import config

KEY = "product_url"
REQUIRED_COLUMNS = {"title", "price_gbp", KEY}


def load_snapshot(path: Path) -> pd.DataFrame:
    """Read a snapshot written by the scrape command (CSV or XLSX)."""
    path = Path(path)
    if path.suffix.lower() in (".xlsx", ".xlsm"):
        df = pd.read_excel(path, dtype={KEY: str})
    else:
        df = pd.read_csv(path, encoding="utf-8-sig", dtype={KEY: str})
    missing = REQUIRED_COLUMNS - set(df.columns)
    if missing:
        raise ValueError(f"{path} is missing column(s): {', '.join(sorted(missing))}")
    if "category" not in df.columns:
        df["category"] = None
    df["price_gbp"] = pd.to_numeric(df["price_gbp"], errors="coerce").round(2)
    return df.drop_duplicates(subset=KEY, keep="last")


def compare_snapshots(previous: pd.DataFrame, current: pd.DataFrame) -> pd.DataFrame:
    """Return one row per change: price_up, price_down, new or removed.

    Products are matched by product_url, which is stable on the target site.
    Unchanged products are not listed.
    """
    columns = [KEY, "title", "category", "price_gbp"]
    merged = previous[columns].merge(
        current[columns], on=KEY, how="outer", suffixes=("_prev", "_curr"), indicator=True
    )

    diff = (merged["price_gbp_curr"] - merged["price_gbp_prev"]).round(2)
    change_type = pd.Series(pd.NA, index=merged.index, dtype="object")
    change_type[merged["_merge"] == "right_only"] = "new"
    change_type[merged["_merge"] == "left_only"] = "removed"
    both = merged["_merge"] == "both"
    change_type[both & (diff > 0)] = "price_up"
    change_type[both & (diff < 0)] = "price_down"

    report = pd.DataFrame(
        {
            "change_type": change_type,
            "title": merged["title_curr"].fillna(merged["title_prev"]),
            "category": merged["category_curr"].fillna(merged["category_prev"]),
            "previous_price_gbp": merged["price_gbp_prev"],
            "current_price_gbp": merged["price_gbp_curr"],
            "price_diff_gbp": diff.where(both),
            "price_diff_pct": (diff / merged["price_gbp_prev"] * 100).round(1).where(both),
            "product_url": merged[KEY],
        }
    )
    report = report[report["change_type"].notna()].copy()
    order = {name: i for i, name in enumerate(config.CHANGE_TYPES)}
    report["_order"] = report["change_type"].map(order)
    report = report.sort_values(["_order", "category", "title"], na_position="last")
    return report.drop(columns="_order").reset_index(drop=True)[config.CHANGE_COLUMNS]


def summarize(report: pd.DataFrame, previous: pd.DataFrame, current: pd.DataFrame) -> Dict[str, int]:
    counts = {name: int((report["change_type"] == name).sum()) for name in config.CHANGE_TYPES}
    matched = len(set(previous[KEY]) & set(current[KEY]))
    counts["unchanged"] = matched - counts["price_up"] - counts["price_down"]
    counts["previous_rows"] = len(previous)
    counts["current_rows"] = len(current)
    return counts
