"""
Create and update the local Fishfinder SQLite database.

Reference data (species, names, habitats, habitat associations) is read from the master
spreadsheet through ``fishfinder_species.py``. Scraper output is imported from
``retrieved/metadata/image_manifest.csv`` when present.

Run from the project root:
    python create_database.py

Properties:
- Idempotent: re-running updates matching rows and never duplicates them.
- Transactional: schema migration and data import each commit only if they succeed.
- Versioned: ``PRAGMA user_version`` tracks the schema; an existing database is backed up
  to ``db/backups/`` before a migration.
- Review data is never overwritten by a re-import: ``variant``, ``photo_slot`` and the
  review status are only set on first import (a human may have corrected them since).
- New images always start with review status ``pending``.
"""

from __future__ import annotations

import csv
import re
import sqlite3
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from .fishfinder_species import (
    ALL_VARIANTS,
    ALLOWED_VARIANTS,
    HABITAT_CODES,
    MasterDataError,
    SpeciesRecord,
    data_quality_warnings,
    habitat_sheet_discrepancies,
    load_habitat_associations,
    load_species,
)

BASE_DIR = Path(__file__).resolve().parents[1]
DB_DIR = BASE_DIR / "db"
DB_PATH = DB_DIR / "fishfinder.sqlite3"
BACKUP_DIR = DB_DIR / "backups"
MANIFEST_PATH = BASE_DIR / "retrieved" / "metadata" / "image_manifest.csv"
DEFAULT_SOURCE_NAME = "Wikimedia Commons"

# ---------------------------------------------------------------------------
# Schema migrations. Append new (version, [statements]) entries; never edit old ones.
# ---------------------------------------------------------------------------

_VARIANT_LIST = ", ".join(f"'{variant}'" for variant in ALL_VARIANTS)

MIGRATIONS: list[tuple[int, list[str]]] = [
    (
        1,
        [
            """
            CREATE TABLE species (
                id INTEGER PRIMARY KEY,
                scientific_name TEXT NOT NULL UNIQUE,
                common_name_it TEXT,
                common_name_en TEXT,
                common_name_fr TEXT,
                recognition_clue TEXT,
                notes TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
            """
            CREATE TABLE licenses (
                id INTEGER PRIMARY KEY,
                license_name TEXT NOT NULL UNIQUE,
                license_family TEXT,
                license_url TEXT,
                reuse_notes TEXT,
                print_ok INTEGER CHECK (print_ok IN (0, 1))  -- NULL = not yet reviewed
            )
            """,
            """
            CREATE TABLE habitats (
                id INTEGER PRIMARY KEY,
                code TEXT NOT NULL UNIQUE,
                name_it TEXT NOT NULL,
                description_en TEXT
            )
            """,
            """
            CREATE TABLE species_habitats (
                species_id INTEGER NOT NULL REFERENCES species(id) ON DELETE CASCADE,
                habitat_id INTEGER NOT NULL REFERENCES habitats(id) ON DELETE CASCADE,
                association TEXT NOT NULL DEFAULT 'unclassified'
                    CHECK (association IN ('primary', 'secondary', 'unclassified')),
                notes TEXT,
                PRIMARY KEY (species_id, habitat_id)
            )
            """,
            """
            CREATE UNIQUE INDEX uq_species_primary_habitat
                ON species_habitats(species_id) WHERE association = 'primary'
            """,
            f"""
            CREATE TABLE images (
                id INTEGER PRIMARY KEY,
                species_id INTEGER NOT NULL REFERENCES species(id) ON DELETE CASCADE,
                file_name TEXT NOT NULL,
                local_path TEXT NOT NULL UNIQUE,
                source_name TEXT NOT NULL DEFAULT '{DEFAULT_SOURCE_NAME}',
                source_page TEXT,
                original_image_url TEXT,
                commons_pageid INTEGER,
                photographer TEXT,
                credit_text TEXT,
                license_id INTEGER REFERENCES licenses(id),
                description TEXT,
                width INTEGER,
                height INTEGER,
                file_size INTEGER,
                content_type TEXT,
                sha256 TEXT,
                search_query TEXT,
                variant TEXT CHECK (variant IS NULL OR variant IN ({_VARIANT_LIST})),
                variant_basis TEXT,
                photo_slot TEXT CHECK (photo_slot IS NULL OR photo_slot IN ('A', 'B', 'C')),
                identification_basis TEXT,
                flags TEXT,
                downloaded_at TEXT,
                imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (species_id, file_name)
            )
            """,
            """
            CREATE UNIQUE INDEX uq_images_species_slot
                ON images(species_id, photo_slot) WHERE photo_slot IS NOT NULL
            """,
            """
            CREATE TABLE image_reviews (
                id INTEGER PRIMARY KEY,
                image_id INTEGER NOT NULL UNIQUE REFERENCES images(id) ON DELETE CASCADE,
                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'approved', 'rejected')),
                reviewer_notes TEXT,
                reviewed_at TEXT,
                CHECK (status = 'pending' OR reviewed_at IS NOT NULL)
            )
            """,
            "CREATE INDEX idx_images_species ON images(species_id)",
            "CREATE INDEX idx_images_sha256 ON images(sha256)",
            "CREATE INDEX idx_reviews_status ON image_reviews(status)",
            "CREATE INDEX idx_species_habitats_habitat ON species_habitats(habitat_id)",
        ],
    ),
    (
        2,
        [
            # External ids for non-Commons sources (e.g. iNaturalist photo/observation ids).
            "ALTER TABLE images ADD COLUMN source_id TEXT",
            "ALTER TABLE images ADD COLUMN observation_id TEXT",
        ],
    ),
]
SCHEMA_VERSION = MIGRATIONS[-1][0]


# ---------------------------------------------------------------------------
# Connection, transactions, migrations
# ---------------------------------------------------------------------------

def connect(db_path: Path) -> sqlite3.Connection:
    """Open a connection in manual-transaction mode with foreign keys enforced."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    if conn.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
        conn.close()
        raise RuntimeError("SQLite could not enable foreign key enforcement.")
    return conn


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """BEGIN ... COMMIT, or ROLLBACK if the block raises."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def backup_database(conn: sqlite3.Connection, version: int, backup_dir: Path = BACKUP_DIR) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target = backup_dir / f"fishfinder_v{version}_{stamp}.sqlite3"
    destination = sqlite3.connect(target)
    try:
        conn.backup(destination)
    finally:
        destination.close()
    return target


def migrate(conn: sqlite3.Connection, backup_dir: Path = BACKUP_DIR) -> int:
    """Apply pending migrations. Returns the resulting schema version."""
    current = conn.execute("PRAGMA user_version").fetchone()[0]
    if current > SCHEMA_VERSION:
        raise RuntimeError(
            f"Database schema v{current} is newer than this script (v{SCHEMA_VERSION})."
        )
    pending = [(version, statements) for version, statements in MIGRATIONS if version > current]
    if not pending:
        return current

    if current > 0:
        backup = backup_database(conn, current, backup_dir)
        print(f"Backed up existing database to: {backup}")

    for version, statements in pending:
        with transaction(conn):
            for statement in statements:
                conn.execute(statement)
            conn.execute(f"PRAGMA user_version = {int(version)}")
        print(f"Applied schema migration v{version}")
    return SCHEMA_VERSION


# ---------------------------------------------------------------------------
# Reference data
# ---------------------------------------------------------------------------

@dataclass
class SeedReport:
    species: int = 0
    associations: int = 0
    not_in_spreadsheet: list[str] = field(default_factory=list)
    habitat_discrepancies: list[str] = field(default_factory=list)
    data_quality: list[str] = field(default_factory=list)


def seed_reference_data(
    conn: sqlite3.Connection,
    species_list: list[SpeciesRecord],
    habitat_sheet: dict[str, set[str]] | None = None,
) -> SeedReport:
    """Upsert species, habitats and habitat associations. Call inside a transaction."""
    report = SeedReport(data_quality=data_quality_warnings(species_list))

    for code, (name_it, description_en) in HABITAT_CODES.items():
        conn.execute(
            """
            INSERT INTO habitats (code, name_it, description_en) VALUES (?, ?, ?)
            ON CONFLICT(code) DO UPDATE SET
                name_it = excluded.name_it, description_en = excluded.description_en
            """,
            (code, name_it, description_en),
        )
    habitat_ids = {
        row["code"]: row["id"] for row in conn.execute("SELECT id, code FROM habitats")
    }

    for record in species_list:
        conn.execute(
            """
            INSERT INTO species (
                scientific_name, common_name_it, common_name_en, common_name_fr,
                recognition_clue, notes
            ) VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(scientific_name) DO UPDATE SET
                common_name_it = excluded.common_name_it,
                common_name_en = excluded.common_name_en,
                common_name_fr = excluded.common_name_fr,
                recognition_clue = excluded.recognition_clue,
                notes = excluded.notes
            """,
            (
                record.scientific_name, record.common_name_it or None,
                record.common_name_en or None, record.common_name_fr or None,
                record.recognition_clue or None, record.notes or None,
            ),
        )
        species_id = conn.execute(
            "SELECT id FROM species WHERE scientific_name = ?", (record.scientific_name,)
        ).fetchone()["id"]
        report.species += 1

        associations: list[tuple[str, str]] = []
        if record.primary_habitat:
            associations.append((record.primary_habitat, "primary"))
        associations += [
            (code, "secondary")
            for code in record.secondary_habitats
            if code != record.primary_habitat
        ]

        # Keep the single-primary rule satisfiable if the spreadsheet changed its primary.
        new_primary_id = habitat_ids.get(record.primary_habitat or "")
        conn.execute(
            """
            UPDATE species_habitats SET association = 'secondary'
            WHERE species_id = ? AND association = 'primary' AND habitat_id IS NOT ?
            """,
            (species_id, new_primary_id),
        )
        for code, association in associations:
            conn.execute(
                """
                INSERT INTO species_habitats (species_id, habitat_id, association)
                VALUES (?, ?, ?)
                ON CONFLICT(species_id, habitat_id) DO UPDATE SET
                    association = excluded.association
                """,
                (species_id, habitat_ids[code], association),
            )
            report.associations += 1

    known = {record.scientific_name for record in species_list}
    report.not_in_spreadsheet = [
        row["scientific_name"]
        for row in conn.execute("SELECT scientific_name FROM species ORDER BY scientific_name")
        if row["scientific_name"] not in known
    ]
    if habitat_sheet is not None:
        report.habitat_discrepancies = habitat_sheet_discrepancies(species_list, habitat_sheet)
    return report


# ---------------------------------------------------------------------------
# Manifest import
# ---------------------------------------------------------------------------

@dataclass
class ImportReport:
    inserted: int = 0
    updated: int = 0
    unknown_species: dict[str, int] = field(default_factory=dict)
    missing_files: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    manifest_found: bool = True

    @property
    def processed(self) -> int:
        return self.inserted + self.updated


def _to_int(value: str | None) -> int | None:
    try:
        return int(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _legacy_variant(search_query: str) -> str | None:
    """Fallback for manifests without a 'variant' column."""
    for variant in ("juvenile", "adult", "female", "male"):
        if re.search(rf"\b{variant}\b", (search_query or "").lower()):
            return variant
    return None


def normalise_local_path(value: str) -> str | None:
    """Return a project-relative POSIX path, or None if unsafe (absolute or escaping)."""
    path = PurePosixPath(value.strip().replace("\\", "/"))
    has_drive = re.match(r"^[A-Za-z]:", value.strip()) is not None
    if not value.strip() or path.is_absolute() or ".." in path.parts or has_drive:
        return None
    return path.as_posix()


def get_or_create_license(
    conn: sqlite3.Connection, name: str, family: str | None, url: str | None
) -> int | None:
    if not name:
        return None
    conn.execute(
        """
        INSERT INTO licenses (license_name, license_family, license_url) VALUES (?, ?, ?)
        ON CONFLICT(license_name) DO UPDATE SET
            license_family = COALESCE(excluded.license_family, licenses.license_family),
            license_url = COALESCE(excluded.license_url, licenses.license_url)
        """,
        (name, family or None, url or None),
    )
    row = conn.execute("SELECT id FROM licenses WHERE license_name = ?", (name,)).fetchone()
    return int(row["id"]) if row else None


def import_manifest(
    conn: sqlite3.Connection, manifest_path: Path, base_dir: Path = BASE_DIR
) -> ImportReport:
    """Import manifest rows. Call inside a transaction. Problems are reported, not hidden."""
    report = ImportReport()
    if not manifest_path.exists():
        report.manifest_found = False
        return report

    allowed_variants = ALLOWED_VARIANTS
    species_ids = {
        row["scientific_name"]: row["id"]
        for row in conn.execute("SELECT id, scientific_name FROM species")
    }

    with manifest_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for line_number, row in enumerate(reader, start=2):
            scientific_name = (row.get("scientific_name") or "").strip()
            file_name = (row.get("file_name") or "").strip()
            raw_path = row.get("local_path") or ""
            label = f"line {line_number} ({scientific_name or '?'} / {file_name or '?'})"

            if not scientific_name or not file_name:
                report.skipped.append(f"{label}: missing scientific_name or file_name")
                continue
            local_path = normalise_local_path(raw_path)
            if local_path is None:
                report.skipped.append(f"{label}: unsafe or empty local_path {raw_path!r}")
                continue

            species_id = species_ids.get(scientific_name)
            if species_id is None:
                report.unknown_species[scientific_name] = (
                    report.unknown_species.get(scientific_name, 0) + 1
                )
                continue

            if not (base_dir / local_path).is_file():
                report.missing_files.append(local_path)
                continue

            variant = (row.get("variant") or "").strip().lower() or (
                None if "variant" in (reader.fieldnames or [])
                else _legacy_variant(row.get("search_query", ""))
            )
            if variant is not None and variant not in allowed_variants.get(scientific_name, ()):
                report.warnings.append(
                    f"{label}: variant {variant!r} is not valid for this species; stored as NULL"
                )
                variant = None

            slot = (row.get("photo_slot") or "").strip().upper() or None
            if slot not in (None, "A", "B", "C"):
                report.warnings.append(f"{label}: invalid photo_slot {slot!r}; ignored")
                slot = None

            license_name = (row.get("licence") or "").strip()
            if not license_name:
                report.warnings.append(f"{label}: no licence recorded; cannot be approved")
            license_id = get_or_create_license(
                conn, license_name, (row.get("licence_family") or "").strip(),
                (row.get("licence_url") or "").strip(),
            )

            existed = conn.execute(
                "SELECT 1 FROM images WHERE local_path = ?", (local_path,)
            ).fetchone() is not None

            try:
                conn.execute(
                    """
                    INSERT INTO images (
                        species_id, file_name, local_path, source_name, source_page,
                        original_image_url, commons_pageid, photographer, credit_text,
                        license_id, description, width, height, file_size, content_type,
                        sha256, search_query, variant, variant_basis, photo_slot,
                        identification_basis, flags, downloaded_at, source_id, observation_id
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                              ?, ?)
                    ON CONFLICT(local_path) DO UPDATE SET
                        source_name = excluded.source_name,
                        source_page = excluded.source_page,
                        original_image_url = excluded.original_image_url,
                        commons_pageid = excluded.commons_pageid,
                        photographer = excluded.photographer,
                        credit_text = excluded.credit_text,
                        license_id = excluded.license_id,
                        description = excluded.description,
                        width = excluded.width,
                        height = excluded.height,
                        file_size = excluded.file_size,
                        content_type = excluded.content_type,
                        sha256 = excluded.sha256,
                        search_query = excluded.search_query,
                        identification_basis = excluded.identification_basis,
                        flags = excluded.flags,
                        source_id = excluded.source_id,
                        observation_id = excluded.observation_id
                    """,
                    (
                        species_id, file_name, local_path,
                        (row.get("source_name") or "").strip() or DEFAULT_SOURCE_NAME,
                        row.get("source_page") or None,
                        row.get("original_image_url") or None,
                        _to_int(row.get("pageid")),
                        row.get("photographer") or None,
                        row.get("credit") or None,
                        license_id,
                        row.get("description") or None,
                        _to_int(row.get("width")), _to_int(row.get("height")),
                        _to_int(row.get("file_size")),
                        row.get("mime") or None,
                        row.get("sha256") or None,
                        row.get("search_query") or None,
                        variant,
                        (row.get("variant_basis") or None) if variant else None,
                        slot,
                        row.get("identification_basis") or None,
                        row.get("flags") or None,
                        row.get("downloaded_at") or None,
                        row.get("source_id") or None,
                        row.get("observation_id") or None,
                    ),
                )
                image_id = conn.execute(
                    "SELECT id FROM images WHERE local_path = ?", (local_path,)
                ).fetchone()["id"]
                # Never touches an existing review: status/notes stay as the reviewer left them.
                conn.execute(
                    """
                    INSERT INTO image_reviews (image_id, status) VALUES (?, 'pending')
                    ON CONFLICT(image_id) DO NOTHING
                    """,
                    (image_id,),
                )
            except sqlite3.IntegrityError as error:
                report.failed.append(f"{label}: {error}")
                continue

            if existed:
                report.updated += 1
            else:
                report.inserted += 1

    return report


# ---------------------------------------------------------------------------
# Reporting and entry point
# ---------------------------------------------------------------------------

def _print_list(title: str, items: list[str], limit: int = 15) -> None:
    if not items:
        return
    print(f"\n{title} ({len(items)}):")
    for item in items[:limit]:
        print(f"  - {item}")
    if len(items) > limit:
        print(f"  ... and {len(items) - limit} more")


def print_summary(
    conn: sqlite3.Connection, db_path: Path, seed: SeedReport, imported: ImportReport,
    manifest_path: Path,
) -> None:
    def count(sql: str) -> int:
        return conn.execute(sql).fetchone()[0]

    print("\nFishfinder database ready")
    print(f"Database:        {db_path} (schema v{SCHEMA_VERSION})")
    print(f"Species:         {count('SELECT COUNT(*) FROM species')}")
    print(f"Habitats:        {count('SELECT COUNT(*) FROM habitats')}")
    print(f"Associations:    {count('SELECT COUNT(*) FROM species_habitats')}")
    print(f"Images:          {count('SELECT COUNT(*) FROM images')}")
    pending = count("SELECT COUNT(*) FROM image_reviews WHERE status = 'pending'")
    approved = count("SELECT COUNT(*) FROM image_reviews WHERE status = 'approved'")
    for row in conn.execute(
        "SELECT source_name, COUNT(*) AS n FROM images GROUP BY source_name ORDER BY source_name"
    ):
        print(f"  from {row['source_name']}: {row['n']}")
    print(f"  pending review: {pending}")
    print(f"  approved:       {approved}")

    if not imported.manifest_found:
        print(f"\nNo image manifest at {manifest_path}; reference data only.")
    else:
        print(
            f"\nManifest import: {imported.inserted} new, {imported.updated} updated, "
            f"{len(imported.skipped)} skipped, {len(imported.failed)} failed, "
            f"{len(imported.missing_files)} missing file(s), "
            f"{sum(imported.unknown_species.values())} row(s) of unknown species"
        )

    _print_list("SPREADSHEET DATA PROBLEMS needing curation", seed.data_quality)
    _print_list("Species in database but not in the spreadsheet", seed.not_in_spreadsheet)
    _print_list(
        "Habitat data differs between the 'Specie' and 'Habitat' sheets "
        "(database uses 'Specie'; please curate)", seed.habitat_discrepancies,
    )
    _print_list(
        "Manifest rows for UNKNOWN species (not imported)",
        [f"{name} x{n}" for name, n in sorted(imported.unknown_species.items())],
    )
    _print_list("Manifest rows whose image file is MISSING (not imported)", imported.missing_files)
    _print_list("Skipped manifest rows", imported.skipped)
    _print_list("FAILED manifest rows", imported.failed)
    _print_list("Warnings", imported.warnings)


def main() -> int:
    try:
        species_list = load_species()
        habitat_sheet = load_habitat_associations()
    except MasterDataError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2

    conn = connect(DB_PATH)
    try:
        migrate(conn)
        with transaction(conn):
            seed = seed_reference_data(conn, species_list, habitat_sheet)
            imported = import_manifest(conn, MANIFEST_PATH)
        print_summary(conn, DB_PATH, seed, imported, MANIFEST_PATH)
    except (sqlite3.Error, OSError, RuntimeError) as error:
        print(f"ERROR: database update failed and was rolled back: {error}", file=sys.stderr)
        return 1
    finally:
        conn.close()

    return 1 if imported.failed else 0


if __name__ == "__main__":
    sys.exit(main())
