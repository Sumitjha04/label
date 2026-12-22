"""Application-wide constants, page sizes, default fields, and label presets."""

from __future__ import annotations

APP_NAME = "OfficeLabel Pro"
APP_VERSION = "1.0.0"
APP_PUBLISHER = "OfficeLabel Systems"
APP_DATA_DIR_NAME = "OfficeLabelPro"

# 1 inch = 25.4 mm; 1 pt = 25.4 / 72 mm
MM_PER_INCH = 25.4
PT_TO_MM = 25.4 / 72.0
MM_TO_PT = 72.0 / 25.4

PAGE_SIZES_MM: dict[str, tuple[float, float]] = {
    "A4": (210.0, 297.0),
    "Letter": (215.9, 279.4),
    "Legal": (215.9, 355.6),
    "A5": (148.0, 210.0),
    "B5": (176.0, 250.0),
    "Custom": (210.0, 297.0),
}

ORIENTATIONS = ("Portrait", "Landscape")

# Required default mapping fields plus common contact fields
DEFAULT_MAPPING_FIELDS: list[str] = [
    "Title",
    "Full Name",
    "Designation",
    "Organization",
    "Address",
    "City",
    "State",
    "Postal Code",
    "Country",
    "Phone",
    "Email",
]

# Aliases used for smart automatic column-to-field matching (lowercase)
FIELD_AUTO_MAP_ALIASES: dict[str, tuple[str, ...]] = {
    "Title": ("title", "salutation", "prefix", "honorific", "mr/ms", "courtesy title"),
    "Full Name": (
        "full name",
        "fullname",
        "name",
        "contact name",
        "recipient",
        "recipient name",
        "person",
        "client name",
        "ambassador name",
        "head of mission",
        "official name",
    ),
    "Designation": (
        "designation",
        "job title",
        "role",
        "position",
        "post",
        "occupation",
        "rank",
        "appointment",
    ),
    "Organization": (
        "organization",
        "organisation",
        "company",
        "company name",
        "org",
        "firm",
        "department",
        "institution",
        "embassy",
        "high commission",
        "mission",
        "consulate",
        "ministry",
        "office",
    ),
    "Address": (
        "address",
        "street",
        "street address",
        "address line 1",
        "addr",
        "mailing address",
        "postal address",
        "chancery address",
        "office address",
        "location",
    ),
    "City": ("city", "town", "district", "municipality"),
    "State": ("state", "province", "region", "county"),
    "Postal Code": (
        "postal code",
        "postcode",
        "zip",
        "zip code",
        "zipcode",
        "pin",
        "pin code",
        "pincode",
    ),
    "Country": ("country", "nation", "country/region"),
    "Phone": (
        "phone",
        "telephone",
        "tel",
        "mobile",
        "cell",
        "phone number",
        "contact no",
        "phones",
    ),
    "Email": ("email", "e-mail", "email address", "mail", "emails"),
}

AVAILABLE_FONT_FAMILIES: list[str] = [
    "Helvetica",
    "Arial",
    "Calibri",
    "Segoe UI",
    "Times New Roman",
    "Georgia",
    "Courier New",
    "Verdana",
    "Tahoma",
]

ALIGNMENTS = ("left", "center", "right")
