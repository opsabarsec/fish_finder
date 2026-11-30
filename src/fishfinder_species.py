"""
Shared reference data for Fishfinder, read from the master spreadsheet.

``Mediterranean_Fish_Game_Master_Database.xlsx`` (project root) is the source of
truth for species, common names, habitats, habitat associations and photo briefs.
Both the scraper and the database script load it through this module so the
species list is defined in exactly one place.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import load_workbook

BASE_DIR = Path(__file__).resolve().parents[1]
MASTER_XLSX = BASE_DIR / "Mediterranean_Fish_Game_Master_Database.xlsx"

# Image variants that are allowed per species (same species, different appearance).
ALLOWED_VARIANTS: dict[str, tuple[str, ...]] = {
    "Chromis chromis": ("adult", "juvenile"),
    "Coris julis": ("male", "female"),
    "Thalassoma pavo": ("male", "female"),
}
ALL_VARIANTS = ("adult", "juvenile", "male", "female")

# Habitat codes -> (Italian name as in the spreadsheet, English description).
HABITAT_CODES: dict[str, tuple[str, str]] = {
    "rocks": ("Rocce", "Rocky reefs and rocky shores"),
    "posidonia": ("Praterie di Posidonia", "Posidonia seagrass meadows"),
    "sandy_bottoms": ("Fondi sabbiosi", "Sandy and muddy bottoms"),
    "open_water": ("Acque libere", "Open water and water column"),
}

# Keyword (lower-case, Italian) -> habitat code. Habitat words that are not one of the
# four card habitats (lagune, estuari) are intentionally unmapped and ignored.
_HABITAT_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("posidonia", "posidonia"),
    ("sabbi", "sandy_bottoms"),
    ("rocc", "rocks"),
    ("acque libere", "open_water"),
    ("acqua libera", "open_water"),
)


class MasterDataError(RuntimeError):
    """Raised when the master spreadsheet is missing or malformed."""


@dataclass(frozen=True)
class SpeciesRecord:
    scientific_name: str
    common_name_it: str
    common_name_en: str
    common_name_fr: str
    primary_habitat: str | None
    secondary_habitats: tuple[str, ...]
    recognition_clue: str
    photo_briefs: tuple[str, str, str]
    notes: str
    variants: tuple[str, ...] = field(default=())
    primary_habitat_raw: str = ""


def habitat_code_for(label: str) -> str | None:
    """Map a spreadsheet habitat label (Italian, free text) to a habitat code."""
    text = (label or "").strip().lower()
    if not text:
        return None
    for keyword, code in _HABITAT_KEYWORDS:
        if keyword in text:
            return code
    return None


def _cell(value: object) -> str:
    return "" if value is None else str(value).strip()


def _split_habitats(value: str) -> list[str]:
    """Split a ';'-separated habitat cell into habitat codes (unknown labels dropped)."""
    codes: list[str] = []
    for part in re.split(r"[;\n]", value):
        code = habitat_code_for(part)
        if code and code not in codes:
            codes.append(code)
    return codes


def load_species(xlsx_path: Path = MASTER_XLSX) -> list[SpeciesRecord]:
    """Read the ``Specie`` sheet and return one record per species, in sheet order."""
    if not xlsx_path.exists():
        raise MasterDataError(f"Master spreadsheet not found: {xlsx_path}")

    try:
        workbook = load_workbook(xlsx_path, read_only=True, data_only=True)
    except (OSError, ValueError) as error:  # corrupt/unsupported file
        raise MasterDataError(f"Cannot read {xlsx_path}: {error}") from error

    try:
        if "Specie" not in workbook.sheetnames:
            raise MasterDataError("Sheet 'Specie' not found in master spreadsheet.")
        rows = list(workbook["Specie"].iter_rows(values_only=True))
    finally:
        workbook.close()

    if not rows:
        raise MasterDataError("Sheet 'Specie' is empty.")

    header = [_cell(value) for value in rows[0]]
    index = {name: position for position, name in enumerate(header)}
    required = [
        "Nome scientifico (principale)", "Italiano", "English", "Français",
        "Habitat primario", "Habitat secondari", "Indizio di riconoscimento",
        "Foto A", "Foto B", "Foto C", "Note scientifiche/editoriali",
    ]
    missing = [name for name in required if name not in index]
    if missing:
        raise MasterDataError(f"Sheet 'Specie' is missing columns: {missing}")

    def get(row: tuple, name: str) -> str:
        position = index[name]
        return _cell(row[position]) if position < len(row) else ""

    species: list[SpeciesRecord] = []
    for row in rows[1:]:
        scientific = get(row, "Nome scientifico (principale)")
        if not scientific:
            continue
        primary_raw = get(row, "Habitat primario")
        primary_codes = _split_habitats(primary_raw)
        species.append(
            SpeciesRecord(
                scientific_name=scientific,
                common_name_it=get(row, "Italiano"),
                common_name_en=get(row, "English"),
                common_name_fr=get(row, "Français"),
                primary_habitat=primary_codes[0] if primary_codes else None,
                secondary_habitats=tuple(_split_habitats(get(row, "Habitat secondari"))),
                recognition_clue=get(row, "Indizio di riconoscimento"),
                photo_briefs=(get(row, "Foto A"), get(row, "Foto B"), get(row, "Foto C")),
                notes=get(row, "Note scientifiche/editoriali"),
                variants=ALLOWED_VARIANTS.get(scientific, ()),
                primary_habitat_raw=primary_raw,
            )
        )
    return species


def data_quality_warnings(species: list[SpeciesRecord]) -> list[str]:
    """Problems in the master spreadsheet that need human curation (never auto-fixed)."""
    warnings: list[str] = []
    for record in species:
        if record.primary_habitat is None:
            warnings.append(
                f"{record.scientific_name}: 'Habitat primario' is {record.primary_habitat_raw!r}, "
                "which is not one of the four habitats; no primary habitat stored"
            )
        if not (record.common_name_it and record.common_name_en and record.common_name_fr):
            warnings.append(f"{record.scientific_name}: missing a common name (IT/EN/FR)")
    return warnings


def habitat_sheet_discrepancies(
    species: list[SpeciesRecord], associations: dict[str, set[str]]
) -> list[str]:
    """Describe species whose 'Specie' habitats differ from the 'Habitat' sheet lists.

    The 'Specie' sheet (primary + secondary) is used for the database; differences are
    reported for human curation rather than resolved automatically.
    """
    messages: list[str] = []
    for record in species:
        from_species_sheet = set(record.secondary_habitats)
        if record.primary_habitat:
            from_species_sheet.add(record.primary_habitat)
        from_habitat_sheet = {
            code for code, names in associations.items() if record.scientific_name in names
        }
        if from_species_sheet != from_habitat_sheet:
            messages.append(
                f"{record.scientific_name}: 'Specie' sheet={sorted(from_species_sheet)} "
                f"vs 'Habitat' sheet={sorted(from_habitat_sheet)}"
            )
    return messages


def load_habitat_associations(xlsx_path: Path = MASTER_XLSX) -> dict[str, set[str]]:
    """Return habitat code -> set of scientific names from the ``Habitat`` sheet."""
    if not xlsx_path.exists():
        raise MasterDataError(f"Master spreadsheet not found: {xlsx_path}")

    workbook = load_workbook(xlsx_path, read_only=True, data_only=True)
    try:
        if "Habitat" not in workbook.sheetnames:
            raise MasterDataError("Sheet 'Habitat' not found in master spreadsheet.")
        rows = list(workbook["Habitat"].iter_rows(values_only=True))
    finally:
        workbook.close()

    associations: dict[str, set[str]] = {}
    for row in rows[1:]:
        code = habitat_code_for(_cell(row[0]) if row else "")
        if code is None:
            continue
        names = {
            name.strip()
            for name in _cell(row[3] if len(row) > 3 else "").split("\n")
            if name.strip()
        }
        associations[code] = names
    return associations
