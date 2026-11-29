from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from openpyxl import load_workbook

from src import create_database as cdb
from src import fishfinder_species as ffs
from src import review_sheet as rs


@pytest.fixture()
def db(tmp_path, monkeypatch):
    """Temporary database with the real species list and 4 pending images."""
    path = tmp_path / "db" / "t.sqlite3"
    conn = cdb.connect(path)
    cdb.migrate(conn, tmp_path / "backups")
    with cdb.transaction(conn):
        cdb.seed_reference_data(conn, ffs.load_species(), ffs.load_habitat_associations())
    rows = [
        ("Sparus aurata", "a1.jpg", None), ("Sparus aurata", "a2.jpg", None),
        ("Chromis chromis", "c1.jpg", "adult"), ("Chromis chromis", "c2.jpg", "adult"),
    ]
    with cdb.transaction(conn):
        for name, file_name, variant in rows:
            species_id = conn.execute(
                "SELECT id FROM species WHERE scientific_name = ?", (name,)
            ).fetchone()["id"]
            conn.execute(
                "INSERT INTO images (species_id, file_name, local_path, variant, photographer,"
                " source_page) VALUES (?, ?, ?, ?, ?, ?)",
                (species_id, file_name, f"retrieved/images/{name.replace(' ', '_')}/{file_name}",
                 variant, "=HYPERLINK(\"x\")", "https://example.org/p"),
            )
            image_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            conn.execute("INSERT INTO image_reviews (image_id, status) VALUES (?, 'pending')",
                         (image_id,))
    conn.close()
    monkeypatch.setattr(rs, "DB_PATH", path)
    monkeypatch.setattr(rs, "BACKUP_DIR", tmp_path / "backups")
    return path


def export(tmp_path: Path) -> Path:
    sheet = tmp_path / "review" / "sheet.xlsx"
    assert rs.run_export(False, sheet, None) == 0
    return sheet


def fill(sheet: Path, **by_file: dict[str, str]) -> None:
    workbook = load_workbook(sheet)
    review = workbook["Review"]
    header = {cell.value: cell.column for cell in review[1]}
    for row in review.iter_rows(min_row=2):
        file_name = row[header["file (in retrieved/)"] - 1].value.rsplit("/", 1)[-1]
        for column, value in by_file.get(file_name, {}).items():
            review.cell(row=row[0].row, column=header[column], value=value)
    workbook.save(sheet)


def statuses(db: Path) -> dict[str, tuple[str, str | None, str | None]]:
    conn = sqlite3.connect(db)
    try:
        return {
            file_name: (status, slot, variant)
            for file_name, status, slot, variant in conn.execute(
                "SELECT i.file_name, r.status, i.photo_slot, i.variant FROM images i "
                "JOIN image_reviews r ON r.image_id = i.id"
            )
        }
    finally:
        conn.close()


def test_export_contents(db, tmp_path):
    sheet = export(tmp_path)
    workbook = load_workbook(sheet)
    assert workbook.sheetnames == ["Instructions", "Review", "Progress", "Clues"]
    review = workbook["Review"]
    headers = {cell.value for cell in review[1]}
    assert "pick" in headers and not {"licence", "licence_checked", "decision"} & headers
    assert review.max_row == 5  # header + 4 images
    assert len(review.data_validations.dataValidation) == 2  # pick, variant_is


def test_scraped_text_is_never_written_as_a_formula():
    from openpyxl import Workbook

    cell = Workbook().active["A1"]
    rs._text(cell, '=HYPERLINK("x")')
    assert cell.data_type == "s" and cell.value == '=HYPERLINK("x")'


def test_export_refuses_to_overwrite_existing_sheet(db, tmp_path):
    sheet = export(tmp_path)
    assert rs.run_export(False, sheet, None) == 2
    assert rs.run_export(True, sheet, None) == 0


def test_import_applies_decisions(db, tmp_path):
    sheet = export(tmp_path)
    fill(
        sheet,
        **{
            "a1.jpg": {"pick": "A-profile", "reviewer": "Ann", "notes": "nice"},
            "a2.jpg": {"pick": "reject"},
            "c1.jpg": {"pick": "spare", "variant_is": "juvenile"},
            "c2.jpg": {"pick": "unsure"},
        },
    )
    assert rs.run_import(sheet, dry_run=False) == 0
    result = statuses(db)
    assert result["a1.jpg"] == ("approved", "A", None)
    assert result["a2.jpg"][0] == "rejected"
    assert result["c1.jpg"] == ("approved", None, "juvenile")  # spare: approved, no slot
    assert result["c2.jpg"][0] == "pending"
    assert list((tmp_path / "backups").glob("fishfinder_before_review_*"))
    conn = sqlite3.connect(db)
    note, reviewed_at = conn.execute(
        "SELECT reviewer_notes, reviewed_at FROM image_reviews r "
        "JOIN images i ON i.id = r.image_id WHERE i.file_name = 'a1.jpg'"
    ).fetchone()
    conn.close()
    assert "reviewer: Ann" in note and "nice" in note and reviewed_at


def test_import_is_repeatable_and_latest_decision_wins(db, tmp_path):
    sheet = export(tmp_path)
    fill(sheet, **{"a1.jpg": {"pick": "spare"}})
    rs.run_import(sheet, dry_run=False)
    rs.run_import(sheet, dry_run=False)
    assert statuses(db)["a1.jpg"][0] == "approved"
    fill(sheet, **{"a1.jpg": {"pick": "reject"}})
    rs.run_import(sheet, dry_run=False)
    assert statuses(db)["a1.jpg"] == ("rejected", None, None)


@pytest.mark.parametrize(
    "values",
    [
        {"pick": "maybe-later"},  # not a known pick
        {"pick": "A-profile", "variant_is": "male"},  # invalid variant for Sparus aurata
    ],
)
def test_invalid_rows_are_not_applied(db, tmp_path, values):
    sheet = export(tmp_path)
    fill(sheet, **{"a1.jpg": values})
    assert rs.run_import(sheet, dry_run=False) == 1
    assert statuses(db)["a1.jpg"][0] == "pending"


@pytest.mark.parametrize(
    "text,expected",
    [
        ("A-profile", ("approve", "A")), ("b", ("approve", "B")), ("C: detail", ("approve", "C")),
        ("spare", ("approve", None)), ("OK", ("approve", None)), ("reject", ("reject", None)),
        ("unsure", ("unsure", None)), ("?", ("unsure", None)), ("banana", None), ("", None),
    ],
)
def test_parse_pick_is_lenient(text, expected):
    assert rs.parse_pick(text) == expected


def test_dry_run_changes_nothing(db, tmp_path):
    sheet = export(tmp_path)
    fill(sheet, **{"a1.jpg": {"pick": "A-profile"}})
    assert rs.run_import(sheet, dry_run=True) == 0
    assert statuses(db)["a1.jpg"][0] == "pending"
    assert not list((tmp_path / "backups").glob("fishfinder_before_review_*"))


def test_edited_file_column_is_rejected(db, tmp_path):
    sheet = export(tmp_path)
    workbook = load_workbook(sheet)
    review = workbook["Review"]
    header = {cell.value: cell.column for cell in review[1]}
    review.cell(row=2, column=header["file (in retrieved/)"], value="images/Other/zzz.jpg")
    review.cell(row=2, column=header["pick"], value="reject")
    workbook.save(sheet)
    assert rs.run_import(sheet, dry_run=False) == 1
    assert all(status == "pending" for status, _, _ in statuses(db).values())


def test_progress_report_flags_missing_variants_and_species_short_of_target(db, tmp_path):
    sheet = export(tmp_path)
    fill(
        sheet,
        **{
            "a1.jpg": {"pick": "A"},
            "c1.jpg": {"pick": "spare"},
        },
    )
    rs.run_import(sheet, dry_run=False)
    conn = cdb.connect(db)
    shortfalls = rs.progress_report(conn)
    conn.close()
    assert any("Chromis chromis" in line and "no approved juvenile" in line for line in shortfalls)
    assert any("Sparus aurata" in line and "2 more" in line for line in shortfalls)


def test_duplicate_slot_in_sheet_is_reported_not_fatal(db, tmp_path):
    sheet = export(tmp_path)
    fill(
        sheet,
        **{
            "a1.jpg": {"pick": "A"},
            "a2.jpg": {"pick": "A"},
            "c1.jpg": {"pick": "B"},
        },
    )
    assert rs.run_import(sheet, dry_run=False) == 1  # one row not applied
    result = statuses(db)
    assert result["a1.jpg"] == ("approved", "A", None)
    assert result["a2.jpg"][0] == "pending"  # untouched
    assert result["c1.jpg"][1] == "B"  # the rest of the import still happened


def test_slots_can_be_swapped_between_imports(db, tmp_path):
    sheet = export(tmp_path)
    fill(
        sheet,
        **{
            "a1.jpg": {"pick": "A"},
            "a2.jpg": {"pick": "B"},
        },
    )
    rs.run_import(sheet, dry_run=False)
    fill(
        sheet,
        **{
            "a1.jpg": {"pick": "B"},
            "a2.jpg": {"pick": "A"},
        },
    )
    assert rs.run_import(sheet, dry_run=False) == 0
    result = statuses(db)
    assert result["a1.jpg"][1] == "B" and result["a2.jpg"][1] == "A"


def test_slot_held_by_untouched_image_is_a_reported_conflict(db, tmp_path):
    first = export(tmp_path)
    fill(first, **{"a1.jpg": {"pick": "A"}})
    rs.run_import(first, dry_run=False)
    # A second sheet that only mentions a2 and asks for the slot a1 already holds
    second = tmp_path / "review" / "second.xlsx"
    rs.run_export(False, second, None)
    fill(second, **{"a2.jpg": {"pick": "A"}})
    assert rs.run_import(second, dry_run=False) == 1
    result = statuses(db)
    assert result["a1.jpg"] == ("approved", "A", None)
    assert result["a2.jpg"][0] == "pending"


def test_review_book_has_one_page_per_species_and_plain_flags(tmp_path):
    from PIL import Image

    from src.helpers import review_book as rb

    images = []
    for number in range(3):
        path = tmp_path / f"{number}.jpg"
        Image.new("RGB", (1600, 1000), (20, 100, 160)).save(path)
        images.append(rb.BookImage(number + 1, path, "", "Wikimedia Commons", 1600, 1000,
                                   "species-not-in-text;captive;licence-version-unspecified"))
    missing = rb.BookImage(9, tmp_path / "gone.jpg", "", "iNaturalist", 0, 0, "")
    species = [
        rb.BookSpecies(
            "Sparus aurata", "Gilthead seabream", "Banda dorata", (), images + [missing]
        ),
        rb.BookSpecies("Coris julis", "Rainbow wrasse", "Livree diverse", ("male", "female"), []),
    ]
    pages = rb.build_review_book(tmp_path / "book.pdf", species)
    assert pages == 2 and (tmp_path / "book.pdf").stat().st_size > 0
    flags = "species-not-in-text;captive;licence-version-unspecified"
    words = [text for text, _ in rb.plain_flags(flags)]
    assert words == ["check species: file text does not name it", "maybe aquarium/captive"]
    assert "1 male + 1 female" in rb._requirement(species[1])


def test_card_selection_follows_reviewer_slots(tmp_path):
    from src.helpers.card_data import ImageRow, select_for_species
    from tests.test_cards import make_species

    def row(image_id, slot, size):
        path = tmp_path / f"{image_id}.jpg"
        path.write_bytes(b"x")
        return ImageRow(image_id, 1, path, "approved", None, slot, size[0], size[1], f"p{image_id}",
                        "CC BY", "Commons", "")

    images = [
        row(1, None, (6000, 4000)),  # sharp but not picked
        row(2, "C", (1300, 900)),
        row(3, "A", (1300, 900)),
        row(4, "B", (1300, 900)),
    ]
    chosen, _ = select_for_species(make_species(), images, include_pending=False, count=3)
    assert [image.image_id for image in chosen] == [3, 4, 2]


def test_review_book_continues_on_extra_pages_for_many_candidates(tmp_path):
    from PIL import Image

    from src.helpers import review_book as rb

    images = []
    for number in range(15):  # more than the 12 cells of one page
        path = tmp_path / f"{number}.jpg"
        Image.new("RGB", (1600, 1000), (20, 100, 160)).save(path)
        images.append(rb.BookImage(number + 1, path, "", "Wikimedia Commons", 1600, 1000, ""))
    species = [rb.BookSpecies("Sparus aurata", "Gilthead seabream", "Banda dorata", (), images)]
    assert rb.build_review_book(tmp_path / "book.pdf", species) == 2
