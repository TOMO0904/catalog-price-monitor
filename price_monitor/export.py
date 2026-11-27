"""Write snapshots and reports to CSV (UTF-8 with BOM) and formatted XLSX."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable, List, Sequence

import pandas as pd
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from . import config

MONEY_FORMAT = '"£"#,##0.00'
INTEGER_COLUMNS = ("rating", "stock_count")
MAX_COLUMN_WIDTH = 60

# Spreadsheet formula injection: a text cell that starts with one of these
# characters can be run as a formula by Excel / Google Sheets.
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_PLAIN_NUMBER = re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$")


def catalog_dataframe(rows: Iterable[dict]) -> pd.DataFrame:
    """Rows -> DataFrame with the standard column order and dtypes."""
    df = pd.DataFrame(list(rows), columns=config.CATALOG_COLUMNS)
    for column in INTEGER_COLUMNS:
        df[column] = pd.to_numeric(df[column], errors="coerce").astype("Int64")
    df["price_gbp"] = pd.to_numeric(df["price_gbp"], errors="coerce").round(2)
    return df


def neutralize_formula(value):
    """Prefix ``'`` to text that a spreadsheet would treat as a formula.

    Only strings are changed, and only when they start with ``= + - @``, a tab
    or a carriage return and are not a plain number (``-2.5`` stays as is).
    Text that already starts with ``'`` is left alone, so the rule can be applied twice.
    """
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        if not _PLAIN_NUMBER.match(value):
            return "'" + value
    return value


def safe_for_spreadsheet(df: pd.DataFrame) -> pd.DataFrame:
    """Copy of ``df`` with formula-like text neutralized; numeric columns are untouched."""
    out = df.copy()
    for column in out.columns:
        if out[column].dtype == object or pd.api.types.is_string_dtype(out[column]):
            out[column] = out[column].map(neutralize_formula)
    return out


def write_csv(df: pd.DataFrame, path: Path) -> Path:
    """UTF-8 with BOM, so Excel shows '£' and accents correctly; Sheets ignores the BOM."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    safe_for_spreadsheet(df).to_csv(path, index=False, encoding="utf-8-sig")
    return path


def write_xlsx(
    df: pd.DataFrame,
    path: Path,
    sheet_name: str,
    money_columns: Sequence[str] = (),
    number_formats: dict | None = None,
) -> Path:
    """Formatted workbook: bold frozen header, filter, fitted widths, numeric money cells."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    formats = {column: MONEY_FORMAT for column in money_columns}
    formats.update(number_formats or {})
    df = safe_for_spreadsheet(df)

    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name=sheet_name)
        sheet = writer.sheets[sheet_name]
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        for index, column in enumerate(df.columns, start=1):
            letter = get_column_letter(index)
            sheet.column_dimensions[letter].width = _column_width(column, df[column])
            if column in formats:
                for (cell,) in sheet.iter_rows(min_row=2, min_col=index, max_col=index):
                    cell.number_format = formats[column]
    return path


def _column_width(header: str, values: pd.Series) -> int:
    lengths: List[int] = [len(str(header))]
    lengths.extend(len(str(v)) for v in values.dropna().head(2000))
    return min(max(lengths) + 2, MAX_COLUMN_WIDTH)


def write_catalog(df: pd.DataFrame, output_dir: Path, name: str) -> tuple[Path, Path]:
    output_dir = Path(output_dir)
    csv_path = write_csv(df, output_dir / f"{name}.csv")
    xlsx_path = write_xlsx(df, output_dir / f"{name}.xlsx", "catalog", money_columns=["price_gbp"])
    return csv_path, xlsx_path
