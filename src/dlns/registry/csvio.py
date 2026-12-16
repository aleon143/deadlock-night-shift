"""Read and write registry CSV files, keeping each row's line number for error messages."""

import csv
import os
import tempfile
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from dlns.registry.issues import Issue, IssueCode, error
from dlns.registry.models import CsvModel


@dataclass(frozen=True, slots=True)
class Row[M: CsvModel]:
    """A parsed record and the CSV line it came from."""

    line: int
    value: M


@dataclass(frozen=True, slots=True)
class TableSpec[M: CsvModel]:
    """A registry file name and the model its rows parse into."""

    filename: str
    model: type[M]


def read_table[M: CsvModel](
    directory: Path, spec: TableSpec[M]
) -> tuple[list[Row[M]], list[Issue]]:
    """Parse ``directory/spec.filename``; bad rows become issues and are left out.

    The header must list exactly the model's columns (any order), so a misspelled
    column is caught instead of silently read as blank.
    """
    path = directory / spec.filename
    if not path.is_file():
        return [], [error(IssueCode.MISSING_FILE, spec.filename, None, "file is missing")]
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        header_issue = _check_header(spec, reader.fieldnames)
        if header_issue is not None:
            return [], [header_issue]
        rows: list[Row[M]] = []
        issues: list[Issue] = []
        for record in reader:
            line = reader.line_num
            if None in record:
                issues.append(_extra_cells(spec.filename, line))
                continue
            try:
                rows.append(Row(line, spec.model.model_validate(record)))
            except ValidationError as exc:
                issues.extend(_value_issues(spec.filename, line, exc))
        return rows, issues


def write_table[M: CsvModel](directory: Path, spec: TableSpec[M], records: Iterable[M]) -> None:
    """Write ``records`` atomically (temporary file, then rename)."""
    path = directory / spec.filename
    fd, tmp_name = tempfile.mkstemp(dir=directory, prefix=f".{spec.filename}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=spec.model.columns(), lineterminator="\n")
            writer.writeheader()
            writer.writerows(record.to_csv_row() for record in records)
        Path(tmp_name).replace(path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def _check_header[M: CsvModel](
    spec: TableSpec[M], fieldnames: Sequence[str] | None
) -> Issue | None:
    expected = spec.model.columns()
    found = [name.strip() for name in fieldnames or []]
    missing = [name for name in expected if name not in found]
    unknown = [name for name in found if name not in expected]
    if not missing and not unknown and len(found) == len(expected):
        return None
    parts = []
    if missing:
        parts.append(f"missing columns {', '.join(missing)}")
    if unknown:
        parts.append(f"unknown columns {', '.join(unknown)}")
    if not parts:
        parts.append("a column appears twice")
    message = f"{'; '.join(parts)} (expected: {','.join(expected)})"
    return error(IssueCode.BAD_HEADER, spec.filename, 1, message)


def _extra_cells(filename: str, line: int) -> Issue:
    return error(IssueCode.BAD_VALUE, filename, line, "row has more cells than the header")


def _value_issues(filename: str, line: int, exc: ValidationError) -> list[Issue]:
    issues = []
    for detail in exc.errors():
        column = ".".join(str(part) for part in detail["loc"] if not isinstance(part, int))
        if detail.get("input") is None and column:
            message = f"{column}: a value is required"
        else:
            reason = detail["msg"].removeprefix("Value error, ")
            message = f"{column}: {reason}" if column else reason
        issues.append(error(IssueCode.BAD_VALUE, filename, line, message))
    return issues
