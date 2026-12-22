"""Tests for Excel/CSV import, multi-sheet selection, blanks, duplicates, and mapping."""

from __future__ import annotations

from pathlib import Path

import openpyxl
import pytest

from src.services.excel_importer import (
    apply_mappings_to_contacts,
    detect_duplicates,
    list_worksheets,
    load_spreadsheet,
    suggest_column_mappings,
)


def test_multi_sheet_import_blanks_duplicates_and_phones(sample_multi_sheet_xlsx: Path) -> None:
    sheets = list_worksheets(str(sample_multi_sheet_xlsx))
    assert sheets == ["Corporate Clients", "Regional Vendors"]

    res1 = load_spreadsheet(str(sample_multi_sheet_xlsx), sheet_name="Corporate Clients")
    # 35 non-blank rows (1 blank row skipped)
    assert len(res1.contacts) == 35
    assert res1.blank_row_skipped == 1

    # Leading zero postal code preserved
    assert res1.contacts[0].raw_data["Zip Code"] == "06061"

    # Multiple phones and emails preserved in single contact record
    assert len(res1.contacts[0].phones) == 3
    assert "+1-312-555-0140" in res1.contacts[0].phones
    assert "+1-312-555-0188" in res1.contacts[0].phones
    assert len(res1.contacts[0].emails) == 2

    # Auto-mapping
    mappings = suggest_column_mappings(res1.columns)
    assert mappings["Full Name"] == "Contact Name"
    assert mappings["Designation"] == "Job Title"
    assert mappings["Organization"] == "Company Name"
    assert mappings["Address"] == "Street Address"
    assert mappings["Postal Code"] == "Zip Code"

    apply_mappings_to_contacts(res1.contacts, mappings)
    dup_count = detect_duplicates(res1.contacts, mappings)
    assert dup_count == 2
    assert res1.contacts[0].is_duplicate is True
    assert res1.contacts[1].is_duplicate is True
    assert res1.contacts[0].duplicate_group == res1.contacts[1].duplicate_group

    # Blank cells handled without 'nan'
    assert res1.contacts[2].mapped_data["Designation"] == ""
    assert res1.contacts[2].mapped_data["Organization"] == ""

    # Second sheet loads independently
    res2 = load_spreadsheet(str(sample_multi_sheet_xlsx), sheet_name="Regional Vendors")
    assert len(res2.contacts) == 2
    assert res2.contacts[0].raw_data["City"] == "Bengaluru"


def test_csv_import_and_invalid_file_handling(sample_csv: Path, tmp_path: Path) -> None:
    sheets = list_worksheets(str(sample_csv))
    assert sheets == ["CSV Data"]
    res = load_spreadsheet(str(sample_csv))
    assert len(res.contacts) == 2
    assert res.contacts[0].raw_data["Postal Code"] == "02108"

    bad_file = tmp_path / "not_excel.txt"
    bad_file.write_text("hello", encoding="utf-8")
    with pytest.raises(ValueError, match="Unsupported"):
        load_spreadsheet(str(bad_file))

    empty_file = tmp_path / "empty.xlsx"
    empty_file.write_bytes(b"")
    with pytest.raises(ValueError, match="empty"):
        load_spreadsheet(str(empty_file))


def test_master_workbook_with_cover_sheet_title_banner_and_sheet_switching(tmp_path: Path) -> None:
    master = tmp_path / "master_directory.xlsx"
    wb = openpyxl.Workbook()

    # Sheet 1: Empty cover sheet
    ws_cover = wb.active
    ws_cover.title = "Cover"

    # Sheet 2: Master sheet with merged banner on row 1, blank row 2, headers on row 3, trailing empty cols
    ws_amb = wb.create_sheet("Ambassadors")
    ws_amb.append(["DIPLOMATIC CORPS MASTER DIRECTORY - 2026"])
    ws_amb.append([])
    ws_amb.append(["S.No", "Salutation", "Full Name", "Designation", "Embassy", "Address", "Pin Code", None, None])
    ws_amb.append([1, "H.E.", "Abdenor Khelifi", "Ambassador", "Embassy of Algeria in New Delhi", "B-6, Anand Niketan, New Delhi - 110021", "110021", None, None])
    ws_amb.append([2, "", "Dikshu Chandra Kukreja", "Honorary Consul General", "Honorary Consulate of Albania", "D-1, Green Park, New Delhi-110016", "110016", None, None])

    # Sheet 3: Different sheet with headers on row 1
    ws_con = wb.create_sheet("Consulates")
    ws_con.append(["Name", "Role", "Organization", "Postal Address", "City"])
    ws_con.append(["John Doe", "Consul", "Consulate of Example", "10 Park Street", "Mumbai"])

    wb.save(master)

    sheets = list_worksheets(str(master))
    assert sheets == ["Cover", "Ambassadors", "Consulates"]

    # Empty cover sheet returns gracefully without raising
    res_cover = load_spreadsheet(str(master), sheet_name="Cover")
    assert res_cover.contacts == []

    # Ambassadors sheet auto-detects row 3 as header and trims empty trailing columns
    res_amb = load_spreadsheet(str(master), sheet_name="Ambassadors")
    assert res_amb.detected_header_row == 3
    assert res_amb.columns == ["S.No", "Salutation", "Full Name", "Designation", "Embassy", "Address", "Pin Code"]
    assert len(res_amb.contacts) == 2
    assert res_amb.contacts[0].raw_data["Full Name"] == "Abdenor Khelifi"
    mappings = suggest_column_mappings(res_amb.columns)
    assert mappings["Organization"] == "Embassy"
    assert mappings["Postal Code"] == "Pin Code"

    # Switching to Consulates sheet reads that sheet cleanly
    res_con = load_spreadsheet(str(master), sheet_name="Consulates")
    assert res_con.detected_header_row == 1
    assert len(res_con.contacts) == 1
    assert res_con.contacts[0].raw_data["City"] == "Mumbai"
