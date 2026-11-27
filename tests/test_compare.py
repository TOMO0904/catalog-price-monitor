import pandas as pd

from price_monitor.compare import compare_snapshots, summarize

URL = "https://books.toscrape.com/catalogue/{}/index.html"


def snapshot(items):
    return pd.DataFrame(
        [
            {"title": t, "category": "Travel", "price_gbp": p, "product_url": URL.format(slug)}
            for slug, t, p in items
        ]
    )


PREVIOUS = snapshot(
    [
        ("a", "Alpha", 10.00),
        ("b", "Bravo", 20.00),
        ("c", "Charlie", 30.00),
        ("d", "Delta", 40.00),
        ("gone", "Gone Book", 5.00),
    ]
)
CURRENT = snapshot(
    [
        ("a", "Alpha", 12.50),
        ("b", "Bravo", 15.00),
        ("c", "Charlie", 30.00),
        ("d", "Delta", 40.004),
        ("fresh", "Fresh Book", 8.00),
    ]
)


def test_four_change_types():
    report = compare_snapshots(PREVIOUS, CURRENT)
    by_title = report.set_index("title")
    assert list(report["change_type"]) == ["price_up", "price_down", "new", "removed"]
    assert by_title.loc["Alpha", "price_diff_gbp"] == 2.5
    assert by_title.loc["Alpha", "price_diff_pct"] == 25.0
    assert by_title.loc["Bravo", "price_diff_gbp"] == -5.0
    assert by_title.loc["Bravo", "price_diff_pct"] == -25.0
    assert pd.isna(by_title.loc["Fresh Book", "previous_price_gbp"])
    assert by_title.loc["Fresh Book", "current_price_gbp"] == 8.0
    assert by_title.loc["Gone Book", "previous_price_gbp"] == 5.0
    assert pd.isna(by_title.loc["Gone Book", "current_price_gbp"])
    # Unchanged rows (and sub-penny float noise) are not reported.
    assert "Charlie" not in by_title.index
    assert "Delta" not in by_title.index


def test_summary_counts():
    report = compare_snapshots(PREVIOUS, CURRENT)
    counts = summarize(report, PREVIOUS, CURRENT)
    assert counts == {
        "price_up": 1,
        "price_down": 1,
        "new": 1,
        "removed": 1,
        "unchanged": 2,
        "previous_rows": 5,
        "current_rows": 5,
    }


def test_identical_snapshots_produce_empty_report():
    report = compare_snapshots(PREVIOUS, PREVIOUS)
    assert report.empty
