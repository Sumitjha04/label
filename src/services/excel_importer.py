"""Spreadsheet import service for multi-sheet XLSX/XLSM, XLS, and CSV files."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

import openpyxl
import pandas as pd
import xlrd

from src.constants import DEFAULT_MAPPING_FIELDS, FIELD_AUTO_MAP_ALIASES
from src.models.project import ContactRecord
from src.models.template import new_id
from src.models.validation import validate_spreadsheet_path

MULTI_VALUE_SPLIT_RE = re.compile(r"[\n;|/]+")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")

_HEADER_HINT_TOKENS = {
    "s.no",
    "sl",
    "sr",
    "sno",
    "id",
    "title",
    "salutation",
    "prefix",
    "name",
    "full name",
    "recipient",
    "designation",
    "rank",
    "post",
    "position",
    "role",
    "organization",
    "organisation",
    "company",
    "embassy",
    "mission",
    "high commission",
    "consulate",
    "office",
    "department",
    "address",
    "street",
    "city",
    "state",
    "country",
    "pin",
    "pincode",
    "pin code",
    "postal",
    "postal code",
    "zip",
    "zip code",
    "phone",
    "mobile",
    "tel",
    "telephone",
    "email",
    "e-mail",
}


@dataclass
class ImportResult:
    """Result returned by loading a worksheet or CSV file."""

    file_path: str
    sheet_name: str
    available_sheets: list[str] = field(default_factory=list)
    columns: list[str] = field(default_factory=list)
    contacts: list[ContactRecord] = field(default_factory=list)
    duplicate_count: int = 0
    blank_row_skipped: int = 0
    detected_header_row: int = 1


def _clean_cell(val: object) -> str:
    if val is None:
        return ""
    if isinstance(val, bool):
        return str(val)
    if isinstance(val, float):
        if val.is_integer():
            return str(int(val))
        return str(val).strip()
    if isinstance(val, (datetime, date)):
        return val.strftime("%Y-%m-%d")
    text = str(val).strip()
    if text.lower() in {"nan", "none", "nat", "<na>"}:
        return ""
    return text


def _normalize_headers(raw_headers: list[object]) -> list[str]:
    """Produce clean, unique, non-empty column header names."""
    seen: dict[str, int] = {}
    cleaned: list[str] = []
    for idx, h in enumerate(raw_headers):
        name = _clean_cell(h)
        if not name or name.lower().startswith("unnamed:"):
            name = f"Column {idx + 1}"
        count = seen.get(name, 0)
        seen[name] = count + 1
        if count > 0:
            name = f"{name} ({count + 1})"
        cleaned.append(name)
    return cleaned


def list_worksheets(file_path: str) -> list[str]:
    """Return list of worksheet names for XLSX/XLSM/XLS, or ['CSV Data'] for CSV."""
    ok, err = validate_spreadsheet_path(file_path)
    if not ok:
        raise ValueError(err)

    path = Path(file_path)
    ext = path.suffix.lower()
    if ext == ".csv":
        return ["CSV Data"]
    if ext in {".xlsx", ".xlsm"}:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        try:
            sheets = [ws.title for ws in wb.worksheets]
            if not sheets:
                sheets = list(wb.sheetnames)
        finally:
            wb.close()
        if not sheets:
            raise ValueError("The Excel workbook contains no worksheets.")
        return sheets
    if ext == ".xls":
        wb = xlrd.open_workbook(str(path), on_demand=True)
        try:
            sheets = list(wb.sheet_names())
        finally:
            wb.release_resources()
        if not sheets:
            raise ValueError("The Excel (.xls) workbook contains no worksheets.")
        return sheets
    raise ValueError(f"Unsupported spreadsheet extension: {ext}")


def _read_csv_raw_rows(path: Path) -> list[tuple[int, list[str]]]:
    encodings = ("utf-8-sig", "utf-8", "cp1252", "latin-1")
    last_err: Exception | None = None
    for enc in encodings:
        try:
            df = pd.read_csv(
                path,
                header=None,
                dtype=str,
                keep_default_na=False,
                encoding=enc,
            )
            rows: list[tuple[int, list[str]]] = []
            for idx, row in enumerate(df.itertuples(index=False, name=None), start=1):
                cells = [_clean_cell(v) for v in row]
                rows.append((idx, cells))
            return rows
        except Exception as exc:
            last_err = exc
    raise ValueError(f"Unable to read CSV file '{path.name}': {last_err}") from last_err


def _read_xlsx_raw_rows(path: Path, sheet_name: str) -> list[tuple[int, list[str]]]:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        if sheet_name not in wb.sheetnames:
            raise ValueError(f"Worksheet '{sheet_name}' was not found in '{path.name}'.")
        ws = wb[sheet_name]
        rows: list[tuple[int, list[str]]] = []
        for row_num, raw_row in enumerate(ws.iter_rows(values_only=True), start=1):
            cells = [_clean_cell(v) for v in raw_row]
            while cells and cells[-1] == "":
                cells.pop()
            rows.append((row_num, cells))
        return rows
    finally:
        wb.close()


def _read_xls_raw_rows(path: Path, sheet_name: str) -> list[tuple[int, list[str]]]:
    wb = xlrd.open_workbook(str(path), on_demand=True)
    try:
        if sheet_name not in wb.sheet_names():
            raise ValueError(f"Worksheet '{sheet_name}' was not found in '{path.name}'.")
        sheet = wb.sheet_by_name(sheet_name)
        rows: list[tuple[int, list[str]]] = []
        for r in range(sheet.nrows):
            cells: list[str] = []
            for c in range(sheet.ncols):
                cell = sheet.cell(r, c)
                if cell.ctype == xlrd.XL_CELL_DATE:
                    dt = xlrd.xldate_as_datetime(cell.value, wb.datemode)
                    cells.append(dt.strftime("%Y-%m-%d"))
                else:
                    cells.append(_clean_cell(cell.value))
            while cells and cells[-1] == "":
                cells.pop()
            rows.append((r + 1, cells))
        return rows
    finally:
        wb.release_resources()


def _trim_empty_columns(rows: list[tuple[int, list[str]]]) -> list[tuple[int, list[str]]]:
    if not rows:
        return []
    max_cols = max((len(cells) for _, cells in rows), default=0)
    if max_cols == 0:
        return []
    non_empty_col_indices = [
        col_i
        for col_i in range(max_cols)
        if any(col_i < len(cells) and cells[col_i] != "" for _, cells in rows)
    ]
    if not non_empty_col_indices:
        return []
    trimmed: list[tuple[int, list[str]]] = []
    for rnum, cells in rows:
        new_cells = [cells[i] if i < len(cells) else "" for i in non_empty_col_indices]
        trimmed.append((rnum, new_cells))
    return trimmed


def _detect_header_index(rows: list[tuple[int, list[str]]]) -> int:
    """Return index into `rows` (0-based) most likely to be the table header row."""
    if not rows:
        return 0
    if len(rows) == 1:
        return 0

    best_idx = 0
    best_score = -1e9
    scan_limit = min(len(rows) - 1, 25)  # Must leave at least 1 data row below if possible

    for idx in range(scan_limit):
        _rnum, cells = rows[idx]
        non_empty = [c for c in cells if c]
        if not non_empty:
            continue

        score = len(non_empty) * 2.0
        if len(non_empty) == 1:
            score -= 8.0  # Merged title banner penalty

        keyword_hits = 0
        for c in non_empty:
            low = re.sub(r"\s+", " ", c.lower().strip())
            if low in _HEADER_HINT_TOKENS or any(tok in low for tok in _HEADER_HINT_TOKENS):
                keyword_hits += 1
        score += keyword_hits * 4.5

        if len(set(c.lower() for c in non_empty)) == len(non_empty):
            score += 2.0
        if all(len(c) <= 45 for c in non_empty):
            score += 1.5

        # Slight preference for earlier rows on ties
        score -= idx * 0.15

        if score > best_score:
            best_score = score
            best_idx = idx

    return best_idx


def _split_multi_values(raw_text: str) -> list[str]:
    if not raw_text:
        return []
    parts = [p.strip() for p in MULTI_VALUE_SPLIT_RE.split(raw_text) if p.strip()]
    expanded: list[str] = []
    for part in parts:
        if "," in part and ("@" in part or sum(ch.isdigit() for ch in part) >= 12):
            for sub in part.split(","):
                s = sub.strip()
                if s:
                    expanded.append(s)
        else:
            expanded.append(part)
    return expanded


def _extract_phones_and_emails(row_dict: dict[str, str]) -> tuple[list[str], list[str]]:
    phones: list[str] = []
    emails: list[str] = []
    seen_phones: set[str] = set()
    seen_emails: set[str] = set()

    for col, val in row_dict.items():
        if not val:
            continue
        col_low = col.lower()
        is_phone_col = any(tok in col_low for tok in ("phone", "tel", "mobile", "cell", "fax", "contact no"))
        is_email_col = any(tok in col_low for tok in ("email", "e-mail", "mail"))

        if is_email_col or EMAIL_RE.search(val):
            found_emails = EMAIL_RE.findall(val)
            candidates = found_emails if found_emails else _split_multi_values(val)
            for em in candidates:
                em_clean = em.strip()
                if em_clean and em_clean.lower() not in seen_emails and ("@" in em_clean or is_email_col):
                    seen_emails.add(em_clean.lower())
                    emails.append(em_clean)

        if is_phone_col:
            for ph in _split_multi_values(val):
                ph_norm = re.sub(r"\s+", " ", ph).strip()
                if ph_norm and ph_norm not in seen_phones:
                    seen_phones.add(ph_norm)
                    phones.append(ph_norm)

    return phones, emails


def load_spreadsheet(
    file_path: str,
    sheet_name: str | None = None,
    header_row: int | None = None,
) -> ImportResult:
    """Import an XLSX, XLSM, XLS, or CSV file into normalized ContactRecord objects.

    Automatically detects the header row in master workbooks with title banners,
    or uses explicit 1-based `header_row` when specified.
    """
    ok, err = validate_spreadsheet_path(file_path)
    if not ok:
        raise ValueError(err)

    path = Path(file_path)
    ext = path.suffix.lower()
    sheets = list_worksheets(file_path)
    chosen_sheet = sheet_name if sheet_name in sheets else sheets[0]

    try:
        if ext == ".csv":
            raw_rows = _read_csv_raw_rows(path)
        elif ext in {".xlsx", ".xlsm"}:
            raw_rows = _read_xlsx_raw_rows(path, chosen_sheet)
        elif ext == ".xls":
            raw_rows = _read_xls_raw_rows(path, chosen_sheet)
        else:
            raise ValueError(f"Unsupported file format: {ext}")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"Failed to read '{path.name}' ({chosen_sheet}): {exc}") from exc

    rows = _trim_empty_columns(raw_rows)
    non_empty_rows = [(rn, c) for rn, c in rows if any(c)]
    if not non_empty_rows:
        return ImportResult(
            file_path=str(path),
            sheet_name=chosen_sheet,
            available_sheets=sheets,
            columns=[],
            contacts=[],
            duplicate_count=0,
            blank_row_skipped=0,
            detected_header_row=1,
        )

    if header_row is not None and header_row >= 1:
        hdr_ne_idx = next((i for i, (rn, _) in enumerate(non_empty_rows) if rn >= header_row), 0)
    else:
        hdr_ne_idx = _detect_header_index(non_empty_rows)

    actual_header_row_num, header_cells = non_empty_rows[hdr_ne_idx]
    columns = _normalize_headers(header_cells)
    hdr_idx = next(i for i, (rn, _) in enumerate(rows) if rn == actual_header_row_num)

    # Trim trailing all-blank rows at bottom of sheet so blank_row_skipped counts in-table blanks only
    last_non_blank_idx = max(
        (i for i, (_rn, c) in enumerate(rows) if any(c)),
        default=hdr_idx,
    )

    contacts: list[ContactRecord] = []
    blank_skipped = 0

    for excel_row_num, cells in rows[hdr_idx + 1 : last_non_blank_idx + 1]:
        padded = list(cells) + [""] * max(0, len(columns) - len(cells))
        raw_data = {col: _clean_cell(val) for col, val in zip(columns, padded)}
        if not any(raw_data.values()):
            blank_skipped += 1
            continue
        phones, emails = _extract_phones_and_emails(raw_data)
        contacts.append(
            ContactRecord(
                record_id=new_id("rec"),
                row_index=excel_row_num - 1,
                raw_data=raw_data,
                mapped_data={},
                phones=phones,
                emails=emails,
                selected=True,
            )
        )

    dup_count = detect_duplicates(contacts)

    return ImportResult(
        file_path=str(path),
        sheet_name=chosen_sheet,
        available_sheets=sheets,
        columns=columns,
        contacts=contacts,
        duplicate_count=dup_count,
        blank_row_skipped=blank_skipped,
        detected_header_row=actual_header_row_num,
    )


def _norm_token(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def suggest_column_mappings(
    source_columns: list[str],
    custom_fields: list[str] | None = None,
) -> dict[str, str]:
    """Automatically suggest target-field -> Excel-column mappings."""
    target_fields = list(DEFAULT_MAPPING_FIELDS)
    if custom_fields:
        for cf in custom_fields:
            if cf not in target_fields:
                target_fields.append(cf)

    normalized_cols = [(col, _norm_token(col)) for col in source_columns]
    mappings: dict[str, str] = {}
    used_cols: set[str] = set()

    # Pass 1: exact alias matches
    for field_name in target_fields:
        aliases = FIELD_AUTO_MAP_ALIASES.get(field_name, (field_name.lower(),))
        norm_aliases = {_norm_token(a) for a in aliases} | {_norm_token(field_name)}
        for orig_col, norm_col in normalized_cols:
            if orig_col in used_cols:
                continue
            if norm_col in norm_aliases:
                mappings[field_name] = orig_col
                used_cols.add(orig_col)
                break

    # Pass 2: partial/contains match for remaining fields
    for field_name in target_fields:
        if field_name in mappings:
            continue
        aliases = FIELD_AUTO_MAP_ALIASES.get(field_name, (field_name.lower(),))
        norm_aliases = [_norm_token(a) for a in aliases] + [_norm_token(field_name)]
        for orig_col, norm_col in normalized_cols:
            if orig_col in used_cols:
                continue
            if any(alias and (alias in norm_col or norm_col in alias) for alias in norm_aliases):
                mappings[field_name] = orig_col
                used_cols.add(orig_col)
                break

    return mappings


def apply_mappings_to_contacts(
    contacts: list[ContactRecord],
    column_mappings: dict[str, str],
) -> None:
    """Populate contact.mapped_data using the given field -> column mappings."""
    for contact in contacts:
        mapped: dict[str, str] = {}
        for field_name, col_name in column_mappings.items():
            if not col_name:
                continue
            val = _clean_cell(contact.raw_data.get(col_name, ""))
            if field_name == "Phone" and contact.phones:
                if val and len(contact.phones) > 1:
                    val = ", ".join(contact.phones)
                elif not val:
                    val = ", ".join(contact.phones)
            elif field_name == "Email" and contact.emails:
                if val and len(contact.emails) > 1:
                    val = ", ".join(contact.emails)
                elif not val:
                    val = ", ".join(contact.emails)
            mapped[field_name] = val
        contact.mapped_data = mapped


def detect_duplicates(
    contacts: list[ContactRecord],
    column_mappings: dict[str, str] | None = None,
) -> int:
    """Detect duplicate records and tag `is_duplicate` & `duplicate_group`."""
    buckets: dict[str, list[ContactRecord]] = {}

    for contact in contacts:
        contact.is_duplicate = False
        contact.duplicate_group = ""

        if contact.mapped_data:
            key_parts = [
                _norm_token(contact.mapped_data.get("Full Name", "")),
                _norm_token(contact.mapped_data.get("Organization", "")),
                _norm_token(contact.mapped_data.get("Address", "")),
                _norm_token(contact.mapped_data.get("Postal Code", "")),
            ]
            if any(key_parts):
                sig = "|".join(key_parts)
            else:
                sig = "|".join(
                    _norm_token(v) for v in contact.mapped_data.values() if _norm_token(v)
                )
        elif column_mappings:
            key_parts = [
                _norm_token(contact.raw_data.get(column_mappings.get("Full Name", ""), "")),
                _norm_token(contact.raw_data.get(column_mappings.get("Organization", ""), "")),
                _norm_token(contact.raw_data.get(column_mappings.get("Address", ""), "")),
                _norm_token(contact.raw_data.get(column_mappings.get("Postal Code", ""), "")),
            ]
            sig = "|".join(key_parts) if any(key_parts) else "|".join(
                _norm_token(v) for v in contact.raw_data.values() if _norm_token(v)
            )
        else:
            sig = "|".join(
                f"{_norm_token(k)}={_norm_token(v)}"
                for k, v in sorted(contact.raw_data.items())
                if _norm_token(v)
            )

        if not sig or sig.replace("|", "") == "":
            continue
        buckets.setdefault(sig, []).append(contact)

    dup_total = 0
    group_idx = 1
    for group in buckets.values():
        if len(group) > 1:
            group_id = f"DUP-{group_idx}"
            group_idx += 1
            for rec in group:
                rec.is_duplicate = True
                rec.duplicate_group = group_id
            dup_total += len(group)

    return dup_total
