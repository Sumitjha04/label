"""Shared pytest fixtures generating realistic multi-sheet spreadsheets and temp SQLite DBs."""

from __future__ import annotations

import os
from pathlib import Path

import openpyxl
import pytest

from src.storage.database import DatabaseManager

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def temp_db(tmp_path: Path) -> DatabaseManager:
    db_file = tmp_path / "test_officelabel.db"
    return DatabaseManager(db_path=db_file)


@pytest.fixture
def sample_multi_sheet_xlsx(tmp_path: Path) -> Path:
    """Create a realistic multi-worksheet Excel workbook with edge cases."""
    xlsx_path = tmp_path / "enterprise_contacts.xlsx"
    wb = openpyxl.Workbook()

    # Sheet 1: Corporate Contacts (35 rows -> 3 pages on 14-up A4, blanks, long strings, duplicates, multi phone/email)
    ws1 = wb.active
    ws1.title = "Corporate Clients"
    headers = [
        "Salutation",
        "Contact Name",
        "Job Title",
        "Company Name",
        "Street Address",
        "City",
        "State",
        "Zip Code",
        "Country",
        "Phone",
        "Secondary Phone",
        "Email",
    ]
    ws1.append(headers)

    # Row 1: Standard complete record with multiple phones & emails
    ws1.append([
        "Dr.",
        "Eleanor Vance-Montgomery",
        "Senior Vice President of Global Supply Chain Operations and Logistics",
        "Northstar Precision Manufacturing Corp.",
        "1450 Industrial Parkway, Building 4, Suite 300B, North Wing",
        "Chicago",
        "IL",
        "06061",  # leading zero preserved
        "United States",
        "+1-312-555-0140; +1-312-555-0199",
        "+1-312-555-0188",
        "e.vance@northstar.example.com; assistant@northstar.example.com",
    ])
    # Row 2: Exact duplicate of Row 1 (different phone)
    ws1.append([
        "Dr.",
        "Eleanor Vance-Montgomery",
        "Senior Vice President of Global Supply Chain Operations and Logistics",
        "Northstar Precision Manufacturing Corp.",
        "1450 Industrial Parkway, Building 4, Suite 300B, North Wing",
        "Chicago",
        "IL",
        "06061",
        "United States",
        "+1-312-555-0140",
        "",
        "e.vance@northstar.example.com",
    ])
    # Row 3: Blank cells (missing designation & organization)
    ws1.append([
        "",
        "Marcus Sterling",
        "",
        "",
        "88 Pinehaven Lane",
        "Portland",
        "OR",
        "97205",
        "United States",
        "+1-503-555-0112",
        "",
        "",
    ])
    # Row 4: Completely blank row (should be skipped cleanly)
    ws1.append([None] * len(headers))

    # Rows 5..37: Additional contacts for multi-page label testing (total 35 valid contacts)
    for i in range(1, 33):
        ws1.append([
            "Ms." if i % 2 == 0 else "Mr.",
            f"Recipient Contact {i:02d}",
            f"Regional Director Division {i}",
            f"Apex Meridian Holdings Group {i}",
            f"{100 + i} Corporate Center Boulevard, Floor {1 + (i % 12)}, Sector {i}",
            "Austin" if i % 3 == 0 else "Seattle",
            "TX" if i % 3 == 0 else "WA",
            f"787{i:02d}",
            "United States",
            f"+1-512-555-{1000 + i:04d}",
            "",
            f"contact{i:02d}@apexmeridian.example.com",
        ])

    # Sheet 2: Vendors
    ws2 = wb.create_sheet("Regional Vendors")
    ws2.append(["Name", "Organization", "Address", "City", "Postal Code", "Country"])
    ws2.append(["Priya Nair", "Meridian Logistics Pvt Ltd", "42 MG Road, Tower B", "Bengaluru", "560001", "India"])
    ws2.append(["Daniel Weber", "Rheinland Packaging GmbH", "Industriestrasse 19", "Frankfurt", "60311", "Germany"])

    wb.save(xlsx_path)
    return xlsx_path


@pytest.fixture
def sample_csv(tmp_path: Path) -> Path:
    csv_path = tmp_path / "mailing_list.csv"
    csv_path.write_text(
        "Title,Full Name,Designation,Organization,Address,City,State,Postal Code,Country,Phone,Email\n"
        "Mr.,Arthur Pendelton,Operations Manager,Crestline Imports,\"742 Evergreen Terrace, Apt 4\",Boston,MA,02108,USA,+1-617-555-0101,+1-617-555-0102|arthur@crestline.example.com\n"
        ",Clara Oswald,,Tardis Logistics,12 Baker Street,London,,NW1 6XE,UK,+44-20-7946-0958,clara@tardis.example.co.uk\n",
        encoding="utf-8",
    )
    return csv_path
