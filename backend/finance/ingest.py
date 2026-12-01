"""Read a source file as text cells, so no amount passes through binary floats."""

import math
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from typing import List, Tuple

import pandas as pd

from finance.models import CalculationError, DataWarning, Severity


def _cell(value: object) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    if isinstance(value, float):
        # Excel stores doubles; 15 significant digits is what Excel itself displays.
        return format(Decimal(format(value, ".15g")), "f")
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return str(value).strip()


def read_table(content: bytes, file_name: str) -> Tuple[pd.DataFrame, List[DataWarning]]:
    """Return a string DataFrame indexed by source row number (header is row 1)."""
    extension = file_name.rsplit(".", 1)[-1].lower()
    warnings: List[DataWarning] = []
    try:
        if extension == "csv":
            frame = pd.read_csv(
                BytesIO(content), dtype=str, keep_default_na=False,
                skip_blank_lines=False, encoding="utf-8-sig",
            )
            if not isinstance(frame.index, pd.RangeIndex):
                raise CalculationError("Data rows have more fields than the header row.")
        elif extension in ("xlsx", "xls"):
            engine = "openpyxl" if extension == "xlsx" else "xlrd"
            with pd.ExcelFile(BytesIO(content), engine=engine) as book:
                if len(book.sheet_names) > 1:
                    warnings.append(DataWarning(
                        code="EXTRA_SHEETS_IGNORED",
                        severity=Severity.WARNING,
                        message=f"Only the first sheet '{book.sheet_names[0]}' was used; "
                                f"{len(book.sheet_names) - 1} other sheet(s) were ignored.",
                    ))
                frame = book.parse(0, dtype=object, keep_default_na=False)
        else:
            raise CalculationError(f"Unsupported file type: {extension}")
    except CalculationError:
        raise
    except Exception as error:
        raise CalculationError(f"Could not read file: {error}") from error

    frame.columns = [str(column).strip() for column in frame.columns]
    if frame.columns.duplicated().any():
        raise CalculationError("Column names must be unique.")
    frame = pd.DataFrame(
        {column: [_cell(v) for v in frame[column]] for column in frame.columns},
        index=range(2, len(frame) + 2),
    )
    blank = (frame == "").all(axis=1)
    return frame[~blank], warnings
