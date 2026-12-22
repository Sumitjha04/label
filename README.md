# OfficeLabel Pro

Standalone Windows desktop application for designing, generating, editing, previewing, and printing address labels from Excel (`.xlsx`, `.xls`) and CSV spreadsheets.

## Key Capabilities

- **Dashboard**: Tracks total projects, active labels generated, recently opened projects, saved templates, and quick-launch actions.
- **Excel & CSV Import**: Reads `.xlsx`, `.xls`, and `.csv` files with worksheet selection, leading-zero preservation, blank-cell handling, multi-phone/multi-email preservation, duplicate record detection, and inline table editing.
- **Column Mapping**: Maps spreadsheet columns to standard fields (`Title`, `Full Name`, `Designation`, `Organization`, `Address`, `City`, `State`, `Postal Code`, `Country`, `Phone`, `Email`) plus user-defined custom fields and reusable mapping profiles.
- **Label Template Designer**: Precision millimetre (`mm`) controls for A4 (default), Letter, Legal, A5, B5, and Custom page sizes, orientation, page margins, label dimensions, horizontal/vertical gaps, rows/columns, and sheet calibration offsets.
- **Visual Label Editor**: Interactive drag-and-drop and numeric `mm` positioning/resizing, font family, size, bold/italic, alignment, line spacing, text wrapping, label padding, static vs. Excel-linked elements, and separate **Individual Label Editing** and **Global Template Editing** modes.
- **Live Preview, PDF Export & Printing**: Full-page and single-label preview matching final PDF geometry, overflow and missing-field diagnostics, exact-scale (`100.0%` default) ReportLab PDF export (all, selected, or individual labels), and direct Windows printing.
- **Offline Storage & Backup**: Local SQLite persistence in `%LOCALAPPDATA%\OfficeLabelPro` with duplicate-overwrite protection, project copying/deletion, imported data clearing, and offline backup/restore archives.

## Project Structure

- `app.py` — Desktop application entry point
- `src/models/` — Template, page settings, project, contact, and validation models
- `src/storage/` — SQLite persistence and offline backup/restore
- `src/services/` — Spreadsheet importer, millimetre layout engine, label generator, ReportLab PDF exporter, and Qt print service
- `src/ui/` — PySide6 corporate interface, interactive design canvases, and workspace pages
- `packaging/` — Icon generator, PyInstaller `.spec`, and Inno Setup `.iss` installer script
- `tests/` — Automated unit, PDF accuracy, and offscreen UI tests

## Running & Building

```powershell
# Run from virtual environment
.\.venv\Scripts\python.exe app.py

# Run test suite
.\.venv\Scripts\python.exe -m pytest -v

# Build standalone Windows application bundle
.\.venv\Scripts\pyinstaller.exe --noconfirm packaging\OfficeLabelPro.spec
```

To build the Windows `.exe` installer, compile `packaging\installer.iss` with Inno Setup 6 (`ISCC.exe`).
