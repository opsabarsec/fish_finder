from __future__ import annotations

import csv
import sqlite3
from pathlib import Path

import pytest

import src.fishfinder_species as ffs
from src import create_database as cdb
from src.helpers.config import CSV_FIELDS


@pytest.fixture(scope="module")
def species_list():
    return ffs.load_species()


@pytest.fixture()
def conn(tmp_path):
    connection = cdb.connect(tmp_path / "test.sqlite3")
    cdb.migrate(connection, tmp_path / "backups")
    yield connection
    connection.close()


def seed(connection, species_list):
    with cdb.transaction(connection):
        return cdb.seed_reference_data(connection, species_list, ffs.load_habitat_associations())


def write_manifest(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS, restval="")
        writer.writeheader()
        writer.writerows(rows)


def manifest_row(tmp_path: Path, scientific="Sparus aurata", name="a.jpg", **extra):
    relative = f"retrieved/images/{scientific.replace(' ', '_')}/{name}"
    if name:
        file_path = tmp_path / relative
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_bytes(b"x")
    row = {
        "scientific_name": scientific, "file_name": name, "local_path": relative,
        "licence": "CC BY-SA 4.0", "licence_family": "CC-BY-SA",
        "licence_url": "https://creativecommons.org/licenses/by-sa/4.0",
        "photographer": "Jane", "source_name": "Wikimedia Commons", "pageid": "42",
        "width": "2000", "height": "1500", "sha256": "ab" * 32, "file_size": "1",
        "mime": "image/jpeg", "review_status": "pending",
    }
    row.update(extra)
    return row


# --- master data ------------------------------------------------------------

def test_master_spreadsheet_has_30_species_with_names(species_list):
    assert len(species_list) == 30
    assert len({s.scientific_name for s in species_list}) == 30
    assert all(s.common_name_it and s.common_name_en and s.common_name_fr for s in species_list)


def test_species_without_valid_primary_habitat_are_reported_not_guessed(species_list):
    missing = {s.scientific_name for s in species_list if s.primary_habitat is None}
    warned = {w.split(":")[0] for w in ffs.data_quality_warnings(species_list)
              if "Habitat primario" in w}
    assert missing == warned
    # every other species has a valid primary habitat
    assert all(s.primary_habitat in ffs.HABITAT_CODES
               for s in species_list if s.scientific_name not in missing)


def test_teaching_variants_stay_one_species(species_list):
    by_name = {s.scientific_name: s for s in species_list}
    assert by_name["Chromis chromis"].variants == ("adult", "juvenile")
    assert by_name["Coris julis"].variants == ("male", "female")
    assert by_name["Thalassoma pavo"].variants == ("male", "female")
    assert not [n for n in by_name if "juvenile" in n.lower() or "female" in n.lower()]


@pytest.mark.parametrize(
    ("label", "code"),
    [("Posidonia", "posidonia"), ("Sabbia", "sandy_bottoms"), ("Rocce", "rocks"),
     ("Acque libere", "open_water"), ("acque libere vicino al reef", "open_water"),
     ("Lagune", None), ("", None)],
)
def test_habitat_code_mapping(label, code):
    assert ffs.habitat_code_for(label) == code


# --- schema and seed --------------------------------------------------------

def test_migration_sets_version_and_enables_foreign_keys(conn):
    assert conn.execute("PRAGMA user_version").fetchone()[0] == cdb.SCHEMA_VERSION
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_migration_is_repeatable_and_backs_up_existing_db(tmp_path):
    db = tmp_path / "x.sqlite3"
    backups = tmp_path / "backups"
    first = cdb.connect(db)
    cdb.migrate(first, backups)
    assert cdb.migrate(first, backups) == cdb.SCHEMA_VERSION
    first.close()
    assert not backups.exists()  # nothing pending -> no backup


def test_seed_is_idempotent(conn, species_list):
    seed(conn, species_list)
    snapshot = [
        conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        for table in ("species", "habitats", "species_habitats", "images")
    ]
    seed(conn, species_list)
    again = [
        conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        for table in ("species", "habitats", "species_habitats", "images")
    ]
    assert snapshot == again
    assert snapshot[0] == 30 and snapshot[1] == 4
    primaries = conn.execute(
        "SELECT COUNT(*) FROM species_habitats WHERE association = 'primary'"
    ).fetchone()[0]
    assert primaries == sum(1 for s in species_list if s.primary_habitat)


def test_changed_primary_habitat_is_applied(conn, species_list):
    seed(conn, species_list)
    sparus = next(s for s in species_list if s.scientific_name == "Sparus aurata")
    changed = [
        ffs.SpeciesRecord(**{**sparus.__dict__, "primary_habitat": "rocks",
                             "secondary_habitats": ("posidonia",)})
        if s is sparus else s
        for s in species_list
    ]
    seed(conn, changed)
    row = conn.execute(
        """SELECT h.code FROM species_habitats sh JOIN habitats h ON h.id = sh.habitat_id
           JOIN species s ON s.id = sh.species_id
           WHERE s.scientific_name = 'Sparus aurata' AND sh.association = 'primary'"""
    ).fetchall()
    assert [r["code"] for r in row] == ["rocks"]


def test_habitat_sheet_discrepancies_are_reported_not_hidden(conn, species_list):
    report = seed(conn, species_list)
    assert report.habitat_discrepancies  # the shipped spreadsheet disagrees with itself


def test_failed_transaction_rolls_back(conn, species_list):
    with pytest.raises(RuntimeError), cdb.transaction(conn):
        cdb.seed_reference_data(conn, species_list)
        raise RuntimeError("boom")
    assert conn.execute("SELECT COUNT(*) FROM species").fetchone()[0] == 0


# --- manifest import --------------------------------------------------------

def run_import(conn, manifest, base):
    with cdb.transaction(conn):
        return cdb.import_manifest(conn, manifest, base)


def test_missing_manifest_is_reported(conn, species_list, tmp_path):
    seed(conn, species_list)
    report = run_import(conn, tmp_path / "nope.csv", tmp_path)
    assert report.manifest_found is False


def test_import_is_idempotent_and_starts_pending(conn, species_list, tmp_path):
    seed(conn, species_list)
    manifest = tmp_path / "retrieved" / "metadata" / "image_manifest.csv"
    write_manifest(manifest, [manifest_row(tmp_path)])

    first = run_import(conn, manifest, tmp_path)
    second = run_import(conn, manifest, tmp_path)

    assert (first.inserted, first.updated) == (1, 0)
    assert (second.inserted, second.updated) == (0, 1)
    assert conn.execute("SELECT COUNT(*) FROM images").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM licenses").fetchone()[0] == 1
    review = conn.execute("SELECT status FROM image_reviews").fetchall()
    assert [r["status"] for r in review] == ["pending"]


def test_reimport_never_overwrites_review_decisions(conn, species_list, tmp_path):
    seed(conn, species_list)
    manifest = tmp_path / "m.csv"
    write_manifest(manifest, [manifest_row(tmp_path, scientific="Chromis chromis",
                                           variant="adult", variant_basis="query-suggested")])
    run_import(conn, manifest, tmp_path)

    conn.execute("UPDATE images SET variant = 'juvenile', photo_slot = 'B'")
    conn.execute("UPDATE image_reviews SET status = 'approved', "
                 "reviewed_at = '2026-01-01T00:00:00Z'")
    run_import(conn, manifest, tmp_path)

    row = conn.execute(
        "SELECT i.variant, i.photo_slot, r.status FROM images i "
        "JOIN image_reviews r ON r.image_id = i.id"
    ).fetchone()
    assert (row["variant"], row["photo_slot"], row["status"]) == ("juvenile", "B", "approved")


def test_unknown_species_reported_and_not_inserted(conn, species_list, tmp_path):
    seed(conn, species_list)
    manifest = tmp_path / "m.csv"
    write_manifest(manifest, [manifest_row(tmp_path, scientific="Pagrus pagrus")])
    report = run_import(conn, manifest, tmp_path)
    assert report.unknown_species == {"Pagrus pagrus": 1}
    assert conn.execute("SELECT COUNT(*) FROM species").fetchone()[0] == 30
    assert conn.execute("SELECT COUNT(*) FROM images").fetchone()[0] == 0


def test_missing_file_and_unsafe_paths_reported(conn, species_list, tmp_path):
    seed(conn, species_list)
    manifest = tmp_path / "m.csv"
    missing = manifest_row(tmp_path, name="gone.jpg")
    (tmp_path / missing["local_path"]).unlink()
    escaping = manifest_row(tmp_path, name="b.jpg", local_path="../outside.jpg")
    absolute = manifest_row(tmp_path, name="c.jpg", local_path="C:\\evil\\c.jpg")
    no_name = manifest_row(tmp_path, name="")
    write_manifest(manifest, [missing, escaping, absolute, no_name])

    report = run_import(conn, manifest, tmp_path)
    assert report.missing_files == [missing["local_path"]]
    assert len(report.skipped) == 3
    assert conn.execute("SELECT COUNT(*) FROM images").fetchone()[0] == 0


def test_invalid_variant_for_species_is_nulled_with_warning(conn, species_list, tmp_path):
    seed(conn, species_list)
    manifest = tmp_path / "m.csv"
    write_manifest(manifest, [manifest_row(tmp_path, variant="juvenile")])  # Sparus aurata
    report = run_import(conn, manifest, tmp_path)
    assert any("not valid for this species" in w for w in report.warnings)
    assert conn.execute("SELECT variant FROM images").fetchone()["variant"] is None


def test_missing_licence_is_warned(conn, species_list, tmp_path):
    seed(conn, species_list)
    manifest = tmp_path / "m.csv"
    write_manifest(manifest, [manifest_row(tmp_path, licence="", licence_family="")])
    report = run_import(conn, manifest, tmp_path)
    assert any("no licence" in w for w in report.warnings)
    assert conn.execute("SELECT license_id FROM images").fetchone()["license_id"] is None


def test_manifest_with_backslash_paths_is_normalised(conn, species_list, tmp_path):
    seed(conn, species_list)
    row = manifest_row(tmp_path)
    row["local_path"] = row["local_path"].replace("/", "\\")
    manifest = tmp_path / "m.csv"
    write_manifest(manifest, [row])
    run_import(conn, manifest, tmp_path)
    stored = conn.execute("SELECT local_path FROM images").fetchone()["local_path"]
    assert "\\" not in stored


# --- constraints ------------------------------------------------------------

def test_review_cannot_be_approved_without_timestamp(conn, species_list, tmp_path):
    seed(conn, species_list)
    manifest = tmp_path / "m.csv"
    write_manifest(manifest, [manifest_row(tmp_path)])
    run_import(conn, manifest, tmp_path)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE image_reviews SET status = 'approved'")


def test_photo_slot_unique_per_species(conn, species_list, tmp_path):
    seed(conn, species_list)
    manifest = tmp_path / "m.csv"
    write_manifest(manifest, [manifest_row(tmp_path, name="a.jpg", photo_slot="A"),
                              manifest_row(tmp_path, name="b.jpg", photo_slot="A")])
    report = run_import(conn, manifest, tmp_path)
    assert len(report.failed) == 1
    assert conn.execute("SELECT COUNT(*) FROM images").fetchone()[0] == 1


def test_import_stores_inaturalist_ids_and_source(conn, species_list, tmp_path):
    seed(conn, species_list)
    name = species_list[0].scientific_name
    image = tmp_path / "retrieved" / "images" / "x.jpg"
    image.parent.mkdir(parents=True)
    image.write_bytes(b"x")
    manifest = tmp_path / "m.csv"
    with manifest.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerow({
            "scientific_name": name, "file_name": "x.jpg", "local_path": "retrieved/images/x.jpg",
            "source_name": "iNaturalist", "source_id": "99", "observation_id": "5",
            "licence": "CC BY-NC", "licence_family": "CC-BY-NC",
        })
    run_import(conn, manifest, tmp_path)
    row = conn.execute("SELECT source_name, source_id, observation_id FROM images").fetchone()
    assert tuple(row) == ("iNaturalist", "99", "5")
