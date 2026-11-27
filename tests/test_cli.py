import csv

import pytest

from price_monitor import cli
from price_monitor.export import catalog_dataframe, write_csv
from price_monitor.fetcher import PoliteFetcher
from tests.conftest import BASE, FakeSession


def _row(slug, title, price):
    return {
        "title": title,
        "category": "Travel",
        "price_gbp": price,
        "rating": 3,
        "availability": "In stock",
        "stock_count": None,
        "upc": None,
        "product_url": f"https://books.toscrape.com/catalogue/{slug}/index.html",
        "scraped_at": "2026-01-01T00:00:00Z",
    }


def test_compare_command_writes_reports(tmp_path, capsys):
    prev = write_csv(
        catalog_dataframe([_row("a", "Alpha", 10.0), _row("b", "Bravo", 3.0)]), tmp_path / "prev.csv"
    )
    curr = write_csv(
        catalog_dataframe([_row("a", "Alpha", 11.0), _row("c", "Café", 4.0)]), tmp_path / "curr.csv"
    )
    out = tmp_path / "out"
    code = cli.main(
        ["compare", "--previous", str(prev), "--current", str(curr), "--output", str(out)]
    )
    assert code == 0
    with open(out / "price_changes.csv", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert [(r["change_type"], r["title"]) for r in rows] == [
        ("price_up", "Alpha"),
        ("new", "Café"),
        ("removed", "Bravo"),
    ]
    assert (out / "price_changes.xlsx").exists()
    assert (out / "price_monitor.log").exists()
    assert "price_up:      1" in capsys.readouterr().out


def test_compare_command_reports_missing_columns(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("name,cost\nx,1\n", encoding="utf-8")
    code = cli.main(
        ["compare", "--previous", str(bad), "--current", str(bad), "--output", str(tmp_path / "out")]
    )
    assert code == 1


def test_delay_below_minimum_is_rejected():
    with pytest.raises(SystemExit):
        cli.main(["scrape", "--delay", "0.5"])


def _locked(path):
    def fail(*args, **kwargs):
        raise PermissionError(13, "Permission denied", str(path))

    return fail


def test_compare_reports_locked_output_file(tmp_path, monkeypatch, capsys):
    snap = write_csv(catalog_dataframe([_row("a", "Alpha", 10.0)]), tmp_path / "snap.csv")
    out = tmp_path / "out"
    monkeypatch.setattr(cli, "write_csv", _locked(out / "price_changes.csv"))
    code = cli.main(
        ["compare", "--previous", str(snap), "--current", str(snap), "--output", str(out)]
    )
    assert code == 1
    err = capsys.readouterr().err
    assert "Cannot write" in err and "price_changes.csv" in err and "close it" in err
    assert "Traceback" not in err


def test_scrape_reports_locked_output_file(tmp_path, monkeypatch, capsys, site_routes, clock):
    fetcher = PoliteFetcher(BASE, session=FakeSession(site_routes), sleep=clock.sleep, clock=clock)
    monkeypatch.setattr(cli, "_make_fetcher", lambda args: fetcher)
    out = tmp_path / "out"
    monkeypatch.setattr(cli, "write_catalog", _locked(out / "current.xlsx"))
    code = cli.main(["scrape", "--categories", "Travel", "--output", str(out), "--name", "current"])
    assert code == 1
    captured = capsys.readouterr()
    assert "Cannot write" in captured.err and "current.xlsx" in captured.err
    assert "Scrape summary" not in captured.out
