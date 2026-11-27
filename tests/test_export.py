import csv

import pandas as pd
import pytest
from openpyxl import load_workbook

from price_monitor import config
from price_monitor.export import (
    catalog_dataframe,
    neutralize_formula,
    write_catalog,
    write_csv,
    write_xlsx,
)

ROWS = [
    {
        "title": 'The "Quoted" Guide, Vol. 1 — £ Edition',
        "category": "Travel",
        "price_gbp": 1234.5,
        "rating": 5,
        "availability": "In stock",
        "stock_count": 3,
        "upc": "a1b2c3d4e5f60708",
        "product_url": "https://books.toscrape.com/catalogue/the-quoted-guide_11/index.html",
        "scraped_at": "2026-01-01T00:00:00Z",
    },
    {
        "title": "Café Crème",
        "category": "Food and Drink",
        "price_gbp": 9.99,
        "rating": 1,
        "availability": "In stock",
        "stock_count": None,
        "upc": None,
        "product_url": "https://books.toscrape.com/catalogue/cafe-creme_12/index.html",
        "scraped_at": "2026-01-01T00:00:00Z",
    },
]


def test_csv_is_utf8_with_bom_and_round_trips(tmp_path):
    csv_path, _ = write_catalog(catalog_dataframe(ROWS), tmp_path, "snap")
    assert csv_path.read_bytes().startswith(b"\xef\xbb\xbf")
    with open(csv_path, encoding="utf-8-sig", newline="") as handle:
        records = list(csv.DictReader(handle))
    assert list(records[0].keys()) == config.CATALOG_COLUMNS
    assert records[0]["title"] == 'The "Quoted" Guide, Vol. 1 — £ Edition'
    assert records[1]["title"] == "Café Crème"
    assert records[0]["price_gbp"] == "1234.5"
    # Missing integers stay empty instead of becoming "nan" or "3.0".
    assert records[0]["stock_count"] == "3"
    assert records[1]["stock_count"] == ""


def test_xlsx_has_frozen_header_widths_and_numeric_prices(tmp_path):
    _, xlsx_path = write_catalog(catalog_dataframe(ROWS), tmp_path, "snap")
    sheet = load_workbook(xlsx_path)["catalog"]
    assert sheet.freeze_panes == "A2"
    assert sheet.auto_filter.ref == "A1:I3"
    assert [c.value for c in sheet[1]] == config.CATALOG_COLUMNS
    assert sheet["A1"].font.bold
    price = sheet["C2"]
    assert isinstance(price.value, float) and price.value == 1234.5
    assert "£" in price.number_format and "0.00" in price.number_format
    assert sheet.column_dimensions["A"].width > len("title") + 2
    assert sheet.column_dimensions["H"].width <= 60
    assert sheet["A2"].value == 'The "Quoted" Guide, Vol. 1 — £ Edition'
    assert sheet["F3"].value is None


@pytest.mark.parametrize(
    "value, expected",
    [
        ("=HYPERLINK(\"http://x\",\"y\")", "'=HYPERLINK(\"http://x\",\"y\")"),
        ("+1+2", "'+1+2"),
        ("-SUM(A1)", "'-SUM(A1)"),
        ("@cmd", "'@cmd"),
        ("\tTabbed", "'\tTabbed"),
        ("\rReturn", "'\rReturn"),
        ("-2.5", "-2.5"),  # a plain number is left alone
        ("+3", "+3"),
        ("1e-3", "1e-3"),
        ("A - B", "A - B"),  # only the first character matters
        ("'=already", "'=already"),  # applying the rule twice changes nothing
        ("", ""),
        (12.5, 12.5),
        (None, None),
    ],
)
def test_neutralize_formula(value, expected):
    assert neutralize_formula(value) == expected


def _injection_rows():
    row = dict(ROWS[1])
    row.update(
        title="=1+1",
        category="@SUM(A1)",
        price_gbp=10.0,
        rating=4,
        stock_count=2,
        upc="-12ab",
        product_url="https://books.toscrape.com/catalogue/x_1/index.html",
    )
    return [row]


def test_csv_and_xlsx_neutralize_formulas_but_keep_numbers(tmp_path):
    df = catalog_dataframe(_injection_rows())
    csv_path, xlsx_path = write_catalog(df, tmp_path, "snap")

    with open(csv_path, encoding="utf-8-sig", newline="") as handle:
        record = next(csv.DictReader(handle))
    assert record["title"] == "'=1+1"
    assert record["category"] == "'@SUM(A1)"
    assert record["upc"] == "'-12ab"
    assert record["price_gbp"] == "10.0"
    assert record["rating"] == "4"

    sheet = load_workbook(xlsx_path)["catalog"]
    assert sheet["A2"].value == "'=1+1"
    assert sheet["A2"].data_type == "s"  # text, not a formula
    assert sheet["C2"].value == 10.0 and sheet["D2"].value == 4 and sheet["F2"].value == 2
    # The DataFrame passed in is not modified.
    assert df.loc[0, "title"] == "=1+1"


def test_negative_numbers_in_reports_stay_numeric(tmp_path):
    report = pd.DataFrame({"title": ["-Minus title"], "price_diff_gbp": [-2.1]})
    write_csv(report, tmp_path / "r.csv")
    write_xlsx(report, tmp_path / "r.xlsx", "r", money_columns=["price_diff_gbp"])
    assert (tmp_path / "r.csv").read_text(encoding="utf-8-sig").splitlines()[1] == "'-Minus title,-2.1"
    sheet = load_workbook(tmp_path / "r.xlsx")["r"]
    assert sheet["B2"].value == -2.1
