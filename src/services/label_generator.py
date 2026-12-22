"""Automatic label generation, template synchronization, and auto-fit helpers."""

from __future__ import annotations

import re

from src.models.project import ContactRecord, GeneratedLabel, Project
from src.models.template import LabelElement, LabelTemplate, new_id
from src.services.layout_engine import compute_element_metrics

_TOKEN_RE = re.compile(r"\{([^{}]+)\}")


def _lookup_contact_field(contact: ContactRecord | None, field: str) -> str:
    if contact is None or not field:
        return ""
    if field in contact.mapped_data:
        return contact.mapped_data[field].strip()
    if field in contact.raw_data:
        return contact.raw_data[field].strip()
    field_low = field.lower()
    for k, v in contact.mapped_data.items():
        if k.lower() == field_low:
            return v.strip()
    for k, v in contact.raw_data.items():
        if k.lower() == field_low:
            return v.strip()
    return ""


def format_field_pattern(pattern: str, contact: ContactRecord | None) -> str:
    """Resolve a multi-field pattern like '{Title} {Full Name}' while removing blank separators."""
    if not pattern:
        return ""
    if contact is None:
        return ""

    # Deduplicate Title prefix if Full Name already begins with Title (e.g. 'H.E.')
    values_cache: dict[str, str] = {}
    for match in _TOKEN_RE.finditer(pattern):
        fname = match.group(1).strip()
        values_cache[fname] = _lookup_contact_field(contact, fname)

    if "Title" in values_cache and "Full Name" in values_cache:
        t_val = values_cache["Title"]
        n_val = values_cache["Full Name"]
        if t_val and n_val and n_val.lower().startswith(t_val.lower() + " "):
            values_cache["Title"] = ""

    def _replace(match: re.Match[str]) -> str:
        fname = match.group(1).strip()
        return values_cache.get(fname, "")

    rendered_lines: list[str] = []
    for raw_line in pattern.replace("\r\n", "\n").split("\n"):
        if not _TOKEN_RE.search(raw_line):
            if raw_line.strip():
                rendered_lines.append(raw_line.strip())
            continue
        substituted = _TOKEN_RE.sub(_replace, raw_line)
        # Clean orphaned separators left by empty tokens
        cleaned = re.sub(r"[ \t]+", " ", substituted).strip()
        # Collapse comma/hyphen artifacts iteratively
        prev = None
        while prev != cleaned:
            prev = cleaned
            cleaned = re.sub(r"\s*,\s*,+", ", ", cleaned)
            cleaned = re.sub(r"\s*,\s*-\s*,", ", ", cleaned)
            cleaned = re.sub(r"\s*-\s*,\s*", ", ", cleaned)
            cleaned = re.sub(r"^\s*[,;-]+\s*", "", cleaned)
            cleaned = re.sub(r"\s*[,;-]+\s*$", "", cleaned)
            cleaned = re.sub(r"\s*,\s*", ", ", cleaned)
            cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
        if cleaned:
            rendered_lines.append(cleaned)

    return "\n".join(rendered_lines)


def resolve_element_text(elem: LabelElement, contact: ContactRecord | None) -> str:
    """Resolve an element's displayed text from static content, single field, or multi-field pattern."""
    if elem.source_type == "static":
        return elem.static_text
    if elem.source_type == "pattern":
        return format_field_pattern(elem.pattern_text, contact)
    return _lookup_contact_field(contact, elem.field_name)


def build_label_from_template(
    project_id: str,
    template: LabelTemplate,
    contact: ContactRecord | None,
    position_index: int,
    auto_fit_long_text: bool = False,
) -> GeneratedLabel:
    """Create a single GeneratedLabel populated from a template and optional contact."""
    elements: list[LabelElement] = []
    for tpl_el in template.elements:
        el = tpl_el.clone()
        el.is_custom_override = False
        el.text_value = resolve_element_text(el, contact)
        if auto_fit_long_text and el.text_value.strip():
            metrics = compute_element_metrics(el, auto_fit=True, min_font_pt=5.5)
            el.font_size_pt = metrics.effective_font_size_pt
        elements.append(el)

    return GeneratedLabel(
        label_id=new_id("lbl"),
        project_id=project_id,
        contact_id=contact.record_id if contact else None,
        position_index=position_index,
        included=True,
        has_custom_override=False,
        elements=elements,
    )


def generate_labels_for_project(
    project: Project,
    only_selected_contacts: bool = True,
    auto_fit_long_text: bool = False,
    preserve_custom_labels: bool = False,
) -> list[GeneratedLabel]:
    """Generate labels for a project (one contact per label by default)."""
    existing_custom_by_contact: dict[str, GeneratedLabel] = {}
    if preserve_custom_labels:
        for lbl in project.labels:
            if lbl.has_custom_override and lbl.contact_id:
                existing_custom_by_contact[lbl.contact_id] = lbl

    target_contacts = [
        c for c in project.contacts if (c.selected if only_selected_contacts else True)
    ]

    generated: list[GeneratedLabel] = []
    for idx, contact in enumerate(target_contacts):
        if preserve_custom_labels and contact.record_id in existing_custom_by_contact:
            custom_lbl = existing_custom_by_contact[contact.record_id]
            custom_lbl.position_index = idx
            generated.append(custom_lbl)
        else:
            generated.append(
                build_label_from_template(
                    project_id=project.project_id,
                    template=project.template,
                    contact=contact,
                    position_index=idx,
                    auto_fit_long_text=auto_fit_long_text,
                )
            )

    project.labels = generated
    return generated


def recompute_label_positions(labels: list[GeneratedLabel]) -> None:
    """Re-index label position_index sequentially after reordering or exclusion."""
    for idx, lbl in enumerate(labels):
        lbl.position_index = idx


def reset_label_to_template(
    label: GeneratedLabel,
    template: LabelTemplate,
    contact: ContactRecord | None,
    auto_fit_long_text: bool = False,
) -> None:
    """Revert an individually modified label back to the global template."""
    rebuilt = build_label_from_template(
        project_id=label.project_id,
        template=template,
        contact=contact,
        position_index=label.position_index,
        auto_fit_long_text=auto_fit_long_text,
    )
    label.elements = rebuilt.elements
    label.has_custom_override = False


def auto_fit_label_elements(label: GeneratedLabel, min_font_pt: float = 5.5) -> int:
    """Adjust font size on overflowing elements in a label so text fits without clipping.

    Returns the number of elements adjusted.
    """
    adjusted = 0
    for el in label.elements:
        if not el.text_value.strip():
            continue
        metrics = compute_element_metrics(el, auto_fit=True, min_font_pt=min_font_pt)
        if metrics.effective_font_size_pt < el.font_size_pt:
            el.font_size_pt = metrics.effective_font_size_pt
            adjusted += 1
    return adjusted


def sync_template_to_labels(
    project: Project,
    preserve_custom_overrides: bool = True,
    auto_fit_long_text: bool = False,
) -> int:
    """Propagate global template changes across all generated labels in the project.

    Returns the count of labels updated.
    """
    contact_by_id = {c.record_id: c for c in project.contacts}
    updated = 0

    for lbl in project.labels:
        if preserve_custom_overrides and lbl.has_custom_override:
            continue
        contact = contact_by_id.get(lbl.contact_id) if lbl.contact_id else None
        old_elements_by_id = {el.element_id: el for el in lbl.elements}

        new_elements: list[LabelElement] = []
        for tpl_el in project.template.elements:
            el = tpl_el.clone()
            prev = old_elements_by_id.get(tpl_el.element_id)
            if prev and prev.is_custom_override and preserve_custom_overrides:
                el.text_value = prev.text_value
                el.is_custom_override = True
            else:
                el.is_custom_override = False
                el.text_value = resolve_element_text(el, contact)
                if auto_fit_long_text and el.text_value.strip():
                    m = compute_element_metrics(el, auto_fit=True, min_font_pt=5.5)
                    el.font_size_pt = m.effective_font_size_pt
            new_elements.append(el)

        lbl.elements = new_elements
        updated += 1

    return updated
