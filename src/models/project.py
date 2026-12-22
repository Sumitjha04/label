"""Project, contact record, column mapping, and generated label models."""

from __future__ import annotations

import copy
from dataclasses import asdict, dataclass, field
from typing import Any

from src.models.template import LabelElement, LabelTemplate, new_id


@dataclass
class ColumnMappingProfile:
    """Saved mapping configuration between Excel columns and label fields."""

    profile_id: str = field(default_factory=lambda: new_id("map"))
    name: str = "Default Mapping"
    mappings: dict[str, str] = field(default_factory=dict)  # label_field -> excel_column
    custom_fields: list[str] = field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ColumnMappingProfile:
        return cls(
            profile_id=data.get("profile_id") or new_id("map"),
            name=data.get("name", "Default Mapping"),
            mappings=dict(data.get("mappings", {})),
            custom_fields=list(data.get("custom_fields", [])),
            created_at=data.get("created_at", ""),
            updated_at=data.get("updated_at", ""),
        )


@dataclass
class ContactRecord:
    """Single imported contact row preserving raw data and multi-value phones/emails."""

    record_id: str = field(default_factory=lambda: new_id("rec"))
    row_index: int = 0
    raw_data: dict[str, str] = field(default_factory=dict)
    mapped_data: dict[str, str] = field(default_factory=dict)
    phones: list[str] = field(default_factory=list)
    emails: list[str] = field(default_factory=list)
    is_duplicate: bool = False
    duplicate_group: str = ""
    selected: bool = True

    def display_title(self) -> str:
        """Best human-readable label for lists and search tables."""
        for key in ("Full Name", "Organization", "Email", "Address"):
            val = self.mapped_data.get(key, "").strip()
            if val:
                return val
        for val in self.raw_data.values():
            if str(val).strip():
                return str(val).strip()
        return f"Row {self.row_index + 1}"

    def search_blob(self) -> str:
        """Lowercased concatenated text for fast search filtering."""
        parts = list(self.mapped_data.values()) + list(self.raw_data.values()) + self.phones + self.emails
        return " ".join(str(p).lower() for p in parts if p)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ContactRecord:
        return cls(
            record_id=data.get("record_id") or new_id("rec"),
            row_index=int(data.get("row_index", 0)),
            raw_data={str(k): str(v) for k, v in data.get("raw_data", {}).items()},
            mapped_data={str(k): str(v) for k, v in data.get("mapped_data", {}).items()},
            phones=[str(x) for x in data.get("phones", [])],
            emails=[str(x) for x in data.get("emails", [])],
            is_duplicate=bool(data.get("is_duplicate", False)),
            duplicate_group=str(data.get("duplicate_group", "")),
            selected=bool(data.get("selected", True)),
        )


@dataclass
class GeneratedLabel:
    """Concrete label instance assigned to a slot, supporting individual overrides."""

    label_id: str = field(default_factory=lambda: new_id("lbl"))
    project_id: str = ""
    contact_id: str | None = None
    position_index: int = 0
    included: bool = True
    has_custom_override: bool = False
    elements: list[LabelElement] = field(default_factory=list)

    def summary_text(self) -> str:
        lines = [el.text_value.strip() for el in self.elements if el.text_value.strip()]
        return " | ".join(lines[:3]) if lines else "(Empty Label)"

    def clone(self) -> GeneratedLabel:
        return copy.deepcopy(self)

    def to_dict(self) -> dict[str, Any]:
        return {
            "label_id": self.label_id,
            "project_id": self.project_id,
            "contact_id": self.contact_id,
            "position_index": self.position_index,
            "included": self.included,
            "has_custom_override": self.has_custom_override,
            "elements": [el.to_dict() for el in self.elements],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GeneratedLabel:
        return cls(
            label_id=data.get("label_id") or new_id("lbl"),
            project_id=data.get("project_id", ""),
            contact_id=data.get("contact_id"),
            position_index=int(data.get("position_index", 0)),
            included=bool(data.get("included", True)),
            has_custom_override=bool(data.get("has_custom_override", False)),
            elements=[LabelElement.from_dict(e) for e in data.get("elements", [])],
        )


@dataclass
class Project:
    """Complete offline label-making project saved in SQLite."""

    project_id: str = field(default_factory=lambda: new_id("prj"))
    name: str = "Untitled Label Project"
    description: str = ""
    source_file_path: str = ""
    source_sheet_name: str = ""
    template_id: str = ""
    template: LabelTemplate = field(default_factory=LabelTemplate)

    source_columns: list[str] = field(default_factory=list)
    column_mappings: dict[str, str] = field(default_factory=dict)  # field -> excel_column
    custom_fields: list[str] = field(default_factory=list)
    contacts: list[ContactRecord] = field(default_factory=list)
    labels: list[GeneratedLabel] = field(default_factory=list)

    created_at: str = ""
    updated_at: str = ""
    last_opened_at: str = ""

    def active_labels(self) -> list[GeneratedLabel]:
        """Return included labels sorted by position_index."""
        return sorted(
            [lbl for lbl in self.labels if lbl.included],
            key=lambda l: l.position_index,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_id": self.project_id,
            "name": self.name,
            "description": self.description,
            "source_file_path": self.source_file_path,
            "source_sheet_name": self.source_sheet_name,
            "template_id": self.template_id,
            "template": self.template.to_dict(),
            "source_columns": list(self.source_columns),
            "column_mappings": dict(self.column_mappings),
            "custom_fields": list(self.custom_fields),
            "contacts": [c.to_dict() for c in self.contacts],
            "labels": [l.to_dict() for l in self.labels],
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "last_opened_at": self.last_opened_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Project:
        tpl_data = data.get("template")
        tpl = LabelTemplate.from_dict(tpl_data) if isinstance(tpl_data, dict) else LabelTemplate()
        return cls(
            project_id=data.get("project_id") or new_id("prj"),
            name=data.get("name", "Untitled Label Project"),
            description=data.get("description", ""),
            source_file_path=data.get("source_file_path", ""),
            source_sheet_name=data.get("source_sheet_name", ""),
            template_id=data.get("template_id", tpl.template_id),
            template=tpl,
            source_columns=list(data.get("source_columns", [])),
            column_mappings=dict(data.get("column_mappings", {})),
            custom_fields=list(data.get("custom_fields", [])),
            contacts=[ContactRecord.from_dict(c) for c in data.get("contacts", [])],
            labels=[GeneratedLabel.from_dict(l) for l in data.get("labels", [])],
            created_at=data.get("created_at", ""),
            updated_at=data.get("updated_at", ""),
            last_opened_at=data.get("last_opened_at", ""),
        )
