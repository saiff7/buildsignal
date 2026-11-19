"""Safe file validation and parsing for CSV, JSON and XLSX uploads.

Uploaded content is treated as untrusted data: extensions are allow-listed, size is capped, content
signatures are checked, formulas are never evaluated (cached values only) and nothing is executed.
"""

from __future__ import annotations

import csv
import io
import json
import zipfile
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import PurePath

from app.core.exceptions import ValidationFailedError

ALLOWED_EXTENSIONS = {"csv", "json", "xlsx"}
MAX_ROWS = 20000


@dataclass
class ParsedRow:
    row_number: int
    locator: str
    values: dict[str, str]


@dataclass
class ParsedTable:
    headers: list[str]
    rows: list[ParsedRow]


def detect_extension(filename: str) -> str:
    # Only the final suffix of the *basename* matters; directories in the client filename are ignored.
    name = PurePath(filename.replace("\\", "/")).name
    if "." not in name:
        raise ValidationFailedError(
            "File has no extension. Accepted types: CSV, JSON, XLSX.", code="unsupported_file_type"
        )
    ext = name.rsplit(".", 1)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValidationFailedError(
            f"Unsupported file type '.{ext}'. Accepted types: CSV, JSON, XLSX.", code="unsupported_file_type"
        )
    return ext


def safe_display_name(filename: str) -> str:
    name = PurePath(filename.replace("\\", "/")).name
    cleaned = "".join(ch for ch in name if ch.isprintable() and ch not in '<>:"|?*')
    return cleaned[:200] or "upload"


def validate_content(content: bytes, ext: str, max_bytes: int) -> None:
    if len(content) == 0:
        raise ValidationFailedError("The uploaded file is empty.", code="empty_file")
    if len(content) > max_bytes:
        raise ValidationFailedError(
            f"The file exceeds the {max_bytes // (1024 * 1024)} MB upload limit.", code="file_too_large"
        )
    if ext == "xlsx":
        if not content.startswith(b"PK\x03\x04"):
            raise ValidationFailedError("The file is not a valid XLSX workbook.", code="invalid_signature")
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as zf:
                names = set(zf.namelist())
        except zipfile.BadZipFile:
            raise ValidationFailedError("The XLSX workbook is corrupt.", code="invalid_signature") from None
        if "[Content_Types].xml" not in names or not any(n.startswith("xl/") for n in names):
            raise ValidationFailedError("The file is not a valid XLSX workbook.", code="invalid_signature")
        if any(n.lower().endswith(".bin") and "vba" in n.lower() for n in names):
            raise ValidationFailedError("Macro-enabled workbooks are not accepted.", code="macro_content")
    else:
        if content.startswith(b"PK\x03\x04") or b"\x00" in content[:4096]:
            raise ValidationFailedError(
                f"The file content does not look like {ext.upper()} text.", code="invalid_signature"
            )
        try:
            content.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise ValidationFailedError("The file must be UTF-8 encoded text.", code="invalid_encoding") from None


def _cell_to_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        if value.hour == value.minute == value.second == 0:
            return value.date().isoformat()
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, list | dict):
        return json.dumps(value, ensure_ascii=False)
    return str(value).strip()


def parse_csv(content: bytes) -> ParsedTable:
    text = content.decode("utf-8-sig")
    reader = csv.reader(io.StringIO(text))
    try:
        headers = [h.strip() for h in next(reader)]
    except StopIteration:
        raise ValidationFailedError("The CSV file has no header row.", code="no_header") from None
    except csv.Error:
        raise ValidationFailedError("The CSV file could not be parsed.", code="malformed_csv") from None
    rows: list[ParsedRow] = []
    try:
        for idx, raw in enumerate(reader, start=2):
            if not any(cell.strip() for cell in raw):
                continue
            values = {h: (raw[i].strip() if i < len(raw) else "") for i, h in enumerate(headers) if h}
            rows.append(ParsedRow(idx, f"row {idx}", values))
            if len(rows) > MAX_ROWS:
                raise ValidationFailedError(f"Files are limited to {MAX_ROWS} rows.", code="too_many_rows")
    except csv.Error:
        raise ValidationFailedError("The CSV file could not be parsed.", code="malformed_csv") from None
    return ParsedTable([h for h in headers if h], rows)


def parse_json(content: bytes) -> ParsedTable:
    try:
        data = json.loads(content.decode("utf-8-sig"))
    except json.JSONDecodeError:
        raise ValidationFailedError("The JSON file could not be parsed.", code="malformed_json") from None
    pointer_prefix = ""
    if isinstance(data, dict) and isinstance(data.get("records"), list):
        records, pointer_prefix = data["records"], "/records"
    elif isinstance(data, list):
        records = data
    else:
        raise ValidationFailedError('JSON must be an array of objects or {"records": [...]}', code="malformed_json")
    if len(records) > MAX_ROWS:
        raise ValidationFailedError(f"Files are limited to {MAX_ROWS} rows.", code="too_many_rows")
    headers: list[str] = []
    rows: list[ParsedRow] = []
    for idx, rec in enumerate(records):
        if not isinstance(rec, dict):
            raise ValidationFailedError(f"JSON element {idx} is not an object.", code="malformed_json")
        for key in rec:
            if str(key) not in headers:
                headers.append(str(key))
        values = {str(k): _cell_to_text(v) for k, v in rec.items()}
        rows.append(ParsedRow(idx + 1, f"{pointer_prefix}/{idx}", values))
    return ParsedTable(headers, rows)


def parse_xlsx(content: bytes) -> ParsedTable:
    from openpyxl import load_workbook

    try:
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception:  # noqa: BLE001 - openpyxl raises many types for corrupt files
        raise ValidationFailedError("The XLSX workbook could not be read.", code="malformed_xlsx") from None
    try:
        ws = wb.worksheets[0]
        iterator = ws.iter_rows(values_only=True)
        try:
            header_row = next(iterator)
        except StopIteration:
            raise ValidationFailedError("The worksheet is empty.", code="no_header") from None
        headers = [_cell_to_text(h) for h in header_row]
        rows: list[ParsedRow] = []
        for idx, raw in enumerate(iterator, start=2):
            cells = [_cell_to_text(c) for c in raw]
            if not any(cells):
                continue
            values = {h: (cells[i] if i < len(cells) else "") for i, h in enumerate(headers) if h}
            rows.append(ParsedRow(idx, f"{ws.title}!A{idx}", values))
            if len(rows) > MAX_ROWS:
                raise ValidationFailedError(f"Files are limited to {MAX_ROWS} rows.", code="too_many_rows")
        return ParsedTable([h for h in headers if h], rows)
    finally:
        wb.close()


def parse_content(content: bytes, ext: str) -> ParsedTable:
    if ext == "csv":
        return parse_csv(content)
    if ext == "json":
        return parse_json(content)
    if ext == "xlsx":
        return parse_xlsx(content)
    raise ValidationFailedError("Unsupported file type.", code="unsupported_file_type")
