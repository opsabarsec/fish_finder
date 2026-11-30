"""Review kit: a picture book, a fill-in spreadsheet, and the import of the decisions.

    python main.py review export            # writes retrieved/review/review_book.pdf and
                                            #        retrieved/review/image_review_sheet.xlsx
    python main.py review import [FILE]     # applies the picks to the database (--dry-run to preview)

Reviewers look at the book (one page per species, all candidates side by side) and fill ONE
drop-down per photo in the sheet: ``pick``. Picks ``A-profile``, ``B-habitat``, ``C-detail`` approve the
photo for that card slot, ``spare`` approves it without a slot, ``reject`` rejects it and
``unsure`` is ignored. The review is about identity and picture quality only; licences are not
part of it (the game is for personal use). Importing is repeatable (the latest pick wins) and the
database is copied to ``db/backups/`` before it changes.
"""

from __future__ import annotations

import argparse
import logging
import shutil
import sqlite3
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from .create_database import BACKUP_DIR, DB_PATH
from .fishfinder_species import ALLOWED_VARIANTS
from .helpers.config import BASE_DIR, RETRIEVED_DIR
from .helpers.progress import ProgressBar, configure_logging
from .helpers.review_book import build_review_book, load_book_data, plain_flags

LOGGER = logging.getLogger("fishfinder.review")
REVIEW_DIR = RETRIEVED_DIR / "review"
SHEET_PATH = REVIEW_DIR / "image_review_sheet.xlsx"
BOOK_PATH = REVIEW_DIR / "review_book.pdf"
TARGET_PER_SPECIES = 3

# What the reviewer chooses in the 'pick' drop-down. Values are self-explanatory on purpose.
PICKS = ("A-profile", "B-habitat", "C-detail", "spare", "reject", "unsure")
SLOTS = ("A", "B", "C")
VARIANTS = ("adult", "juvenile", "male", "female")

# (header, width, filled-by-reviewer?)
COLUMNS: list[tuple[str, int, bool]] = [
    ("image_id", 9, False),
    ("species", 26, False),
    ("stored_variant", 13, False),
    ("warnings", 46, False),
    ("file (in retrieved/)", 50, False),
    ("source_page", 13, False),
    ("pick", 14, True),
    ("variant_is", 11, True),
    ("notes", 40, True),
    ("reviewer", 14, True),
]
COL = {name: index + 1 for index, (name, _, _) in enumerate(COLUMNS)}
GREY = PatternFill("solid", fgColor="EDEDED")
INPUT = PatternFill("solid", fgColor="FFF8DC")
HEADER = PatternFill("solid", fgColor="005F7C")
REVIEWER_HEADER = PatternFill("solid", fgColor="B8860B")


def _text(cell: Any, value: Any) -> None:
    """Write a value as plain text so scraped strings starting with '=' are never formulas."""
    cell.value = "" if value is None else str(value)
    cell.data_type = "s"


def parse_pick(pick: str) -> tuple[str, str | None] | None:
    """Return (decision, slot) for a pick, or None if it is not understood.

    decision is 'approve', 'reject' or 'unsure'. Lenient on case and wording
    ('a', 'A-profile', 'ok' ...).
    """
    value = pick.strip().lower()
    if not value:
        return None
    if value[0] in "abc" and (len(value) == 1 or value[1] in "-:_ ."):
        return "approve", value[0].upper()
    if value in {"spare", "ok", "good", "approve", "yes"}:
        return "approve", None
    if value in {"reject", "no", "bad", "x"}:
        return "reject", None
    if value in {"unsure", "?", "maybe"}:
        return "unsure", None
    return None


# --- export -------------------------------------------------------------------------------

def _load_rows(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT i.id, s.scientific_name, i.variant, i.local_path, i.source_page, i.flags,
               COALESCE(r.status, 'pending') AS status
        FROM images i
        JOIN species s ON s.id = i.species_id
        LEFT JOIN image_reviews r ON r.image_id = i.id
        ORDER BY s.id, COALESCE(i.variant, ''), i.id
        """
    ).fetchall()


def _add_validation(sheet: Any, header: str, values: tuple[str, ...], last_row: int) -> None:
    validation = DataValidation(
        type="list", formula1='"' + ",".join(values) + '"', allow_blank=True,
        showErrorMessage=True, errorTitle="Invalid value", error="Pick a value from the list.",
    )
    sheet.add_data_validation(validation)
    letter = get_column_letter(COL[header])
    validation.add(f"{letter}2:{letter}{last_row}")


def _instructions(sheet: Any) -> None:
    lines = [
        ("Image review sheet", True),
        ("", False),
        ("Goal: choose the 3 best photos per species for the printed cards.", False),
        ("", False),
        ("1. Open review_book.pdf (same Drive folder). One page per species: all candidate photos, each with a # number.", False),
        ("2. Find the same # in this sheet (column image_id; rows are grouped by species) and fill the yellow 'pick' cell:", False),
        ("      A-profile   best clear side view of the fish (your first choice)", False),
        ("      B-habitat   fish in its environment / behaviour", False),
        ("      C-detail    a detail, or a colour / size variation", False),
        ("      spare       good photo, not one of the best three", False),
        ("      reject      wrong fish, bad quality, market/dead fish, text on picture...", False),
        ("      unsure      leave for a second look (ignored by the import)", False),
        ("   Use each of A, B, C once per species. Leave photos you have not looked at empty.", False),
        ("3. Only if the stored variant is wrong (Chromis chromis: adult/juvenile, Coris julis and Thalassoma pavo: male/female): fill 'variant_is'.", False),
        ("4. 'notes' and 'reviewer' are optional. Licences are NOT part of this review.", False),
        ("5. If fewer than 3 photos of a species are good, pick the good ones and write 'need more photos' in notes.", False),
        ("", False),
        ("Chromis chromis needs an adult AND a juvenile among its 3; Coris julis and Thalassoma pavo each need a male AND a female.", True),
        ("The Progress tab counts your picks per species. Split the species between reviewers.", False),
        ("When done: File > Download > Microsoft Excel (.xlsx) and send it back.", False),
    ]
    for row, (text, bold) in enumerate(lines, start=1):
        cell = sheet.cell(row=row, column=1, value=text)
        cell.font = Font(bold=bold, size=14 if row == 1 else 11)
    sheet.column_dimensions["A"].width = 130


def export_workbook(
    rows: list[sqlite3.Row], clues: list[tuple[str, str, str]], path: Path
) -> None:
    workbook = Workbook()
    instructions = workbook.active
    instructions.title = "Instructions"
    _instructions(instructions)

    sheet = workbook.create_sheet("Review")
    for name, width, reviewer_field in COLUMNS:
        column = COL[name]
        cell = sheet.cell(row=1, column=column, value=name)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = REVIEWER_HEADER if reviewer_field else HEADER
        cell.alignment = Alignment(wrap_text=True, vertical="center")
        sheet.column_dimensions[get_column_letter(column)].width = width

    for row_number, row in enumerate(rows, start=2):
        warnings = "; ".join(text for text, is_warning in plain_flags(row["flags"] or "")
                             if is_warning)
        values = {
            "image_id": row["id"], "species": row["scientific_name"],
            "stored_variant": row["variant"] or "", "warnings": warnings,
            "file (in retrieved/)": row["local_path"].removeprefix("retrieved/"),
        }
        for name, value in values.items():
            cell = sheet.cell(row=row_number, column=COL[name])
            if name == "image_id":
                cell.value = int(value)
            else:
                _text(cell, value)
        link_cell = sheet.cell(row=row_number, column=COL["source_page"])
        _text(link_cell, "source")
        if (row["source_page"] or "").startswith("https://"):
            link_cell.hyperlink = row["source_page"]
            link_cell.font = Font(color="0563C1", underline="single")
        for name, _, reviewer_field in COLUMNS:
            sheet.cell(row=row_number, column=COL[name]).fill = INPUT if reviewer_field else GREY

    last_row = len(rows) + 1
    _add_validation(sheet, "pick", PICKS, last_row)
    _add_validation(sheet, "variant_is", VARIANTS, last_row)

    pick_letter = get_column_letter(COL["pick"])
    area = f"A2:{get_column_letter(len(COLUMNS))}{last_row}"
    for prefix, colour in (("A", "C6EFCE"), ("B", "C6EFCE"), ("C", "C6EFCE"),
                           ("spare", "E2F0D9"), ("reject", "FFC7CE"), ("unsure", "FFEB9C")):
        test = f'LEFT(${pick_letter}2,{len(prefix)})="{prefix}"'
        sheet.conditional_formatting.add(
            area,
            FormulaRule(formula=[test],
                        fill=PatternFill("solid", bgColor=colour, fgColor=colour)),
        )
    sheet.freeze_panes = "C2"
    sheet.auto_filter.ref = f"A1:{get_column_letter(len(COLUMNS))}{last_row}"

    progress = workbook.create_sheet("Progress")
    headers = ["species", "A", "B", "C", "spare", "rejected", "unsure", "not looked at",
               "slots missing"]
    for column, title in enumerate(headers, start=1):
        cell = progress.cell(row=1, column=column, value=title)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = HEADER
    species_letter = get_column_letter(COL["species"])
    names = list(dict.fromkeys(row["scientific_name"] for row in rows))

    def count(index: int, prefix: str) -> str:
        return (
            f"=COUNTIFS(Review!${species_letter}:${species_letter},$A{index},"
            f'Review!${pick_letter}:${pick_letter},"{prefix}*")'
        )

    for index, name in enumerate(names, start=2):
        progress.cell(row=index, column=1, value=name)
        for column, prefix in enumerate(("A", "B", "C", "spare", "reject", "unsure"), start=2):
            progress.cell(row=index, column=column, value=count(index, prefix))
        progress.cell(
            row=index, column=8,
            value=f"=COUNTIFS(Review!${species_letter}:${species_letter},$A{index})"
                  f"-SUM(B{index}:G{index})",
        )
        progress.cell(row=index, column=9,
                      value=f"=3-MIN(1,B{index})-MIN(1,C{index})-MIN(1,D{index})")
    total = len(names) + 2
    progress.cell(row=total, column=1, value="TOTAL").font = Font(bold=True)
    for column in range(2, 10):
        letter = get_column_letter(column)
        progress.cell(row=total, column=column, value=f"=SUM({letter}2:{letter}{total - 1})")
    progress.column_dimensions["A"].width = 30
    for column in range(2, 10):
        progress.column_dimensions[get_column_letter(column)].width = 13
    progress.freeze_panes = "B2"

    reference = workbook.create_sheet("Clues")
    for column, title in enumerate(["species", "English name", "clue (Italian)"], start=1):
        cell = reference.cell(row=1, column=column, value=title)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = HEADER
    for index, (name, english, clue) in enumerate(clues, start=2):
        _text(reference.cell(row=index, column=1), name)
        _text(reference.cell(row=index, column=2), english)
        _text(reference.cell(row=index, column=3), clue)
    for letter, width in (("A", 28), ("B", 32), ("C", 100)):
        reference.column_dimensions[letter].width = width

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".xlsx.tmp")
    workbook.save(temporary)
    temporary.replace(path)


def run_export(
    force: bool,
    path: Path,
    book_path: Path | None = BOOK_PATH,
    species: list[str] | None = None,
    only_pending: bool = False,
) -> int:
    if path.exists() and not force:
        LOGGER.error(
            "%s already exists and may contain reviewers' work; not overwriting. "
            "Use --force to replace it, or --out for a new file.", path,
        )
        return 2
    try:
        conn = _open(DB_PATH)
    except (FileNotFoundError, sqlite3.Error) as error:
        LOGGER.error("%s", error)
        return 2
    try:
        rows = _load_rows(conn)
        if species:
            wanted = {name.strip().lower() for name in species}
            rows = [row for row in rows if row["scientific_name"].lower() in wanted]
        if only_pending:
            rows = [row for row in rows if row["status"] == "pending"]
        if not rows:
            LOGGER.error("No images match the filters (species / pending only).")
            return 2
        clues = [
            (r["scientific_name"], r["common_name_en"] or "", r["recognition_clue"] or "")
            for r in conn.execute("SELECT * FROM species ORDER BY id")
        ]
        book_data = (
            load_book_data(conn, BASE_DIR, ALLOWED_VARIANTS, {row["id"] for row in rows})
            if book_path else []
        )
    finally:
        conn.close()
    try:
        export_workbook(rows, clues, path)
        pages = 0
        if book_path:
            with ProgressBar(len(book_data), "Review book") as bar:
                pages = build_review_book(
                    book_path, book_data,
                    lambda number, total: bar.update(detail=f"{number}/{total}"),
                )
    except OSError as error:
        LOGGER.error("Could not write the review files (open in another program?): %s", error)
        return 1
    states = Counter(row["status"] for row in rows)
    print(f"Review sheet: {path}")
    if book_path:
        print(f"Review book:  {book_path} ({pages} pages, one per species)")
    print(f"{len(rows)} images ({', '.join(f'{k} {v}' for k, v in sorted(states.items()))}); "
          f"{len({r['scientific_name'] for r in rows})} species")
    print("Next: upload retrieved/images, the book and the sheet to the shared Drive "
          "(see retrieved/review/reviewing_guidelines.md).")
    return 0


# --- import -------------------------------------------------------------------------------

def _open(path: Path) -> sqlite3.Connection:
    if not path.is_file():
        raise FileNotFoundError(f"Database not found: {path} (run: python main.py database)")
    conn = sqlite3.connect(path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _cell(row: tuple[Any, ...], index: dict[str, int], name: str) -> str:
    position = index.get(name)
    if position is None or position >= len(row) or row[position] is None:
        return ""
    return str(row[position]).strip()


def read_decisions(path: Path) -> tuple[list[dict[str, str]], list[str]]:
    """Return (rows with a pick, problems). Rows without a pick are skipped silently."""
    problems: list[str] = []
    workbook = load_workbook(path, read_only=True, data_only=True)
    if "Review" not in workbook.sheetnames:
        raise ValueError("The workbook has no 'Review' sheet.")
    rows = workbook["Review"].iter_rows(values_only=True)
    header = next(rows, None)
    if header is None:
        raise ValueError("The 'Review' sheet is empty.")
    index = {str(title).strip(): position for position, title in enumerate(header) if title}
    missing = [name for name, _, _ in COLUMNS if name not in index]
    if missing:
        raise ValueError(f"The 'Review' sheet lacks columns: {', '.join(missing)}")

    decisions: list[dict[str, str]] = []
    for line, row in enumerate(rows, start=2):
        pick = _cell(row, index, "pick")
        if not pick:
            continue
        record = {name: _cell(row, index, name) for name, _, _ in COLUMNS}
        record["line"] = str(line)
        parsed = parse_pick(pick)
        if parsed is None:
            problems.append(f"row {line}: unknown pick {pick!r}")
            continue
        record["decision"], record["slot"] = parsed[0], parsed[1] or ""
        decisions.append(record)
    workbook.close()
    return decisions, problems


def validate_decision(record: dict[str, str], db_row: sqlite3.Row | None) -> str | None:
    """Return a problem description, or None if the pick can be applied."""
    line = record["line"]
    if db_row is None or not record["image_id"].isdigit():
        return f"row {line}: image_id {record['image_id']!r} not found in the database"
    if db_row["file_name"] not in record["file (in retrieved/)"]:
        return f"row {line}: file name does not match image_id {record['image_id']} (sheet edited?)"
    variant = record["variant_is"].lower()
    if variant and variant not in ALLOWED_VARIANTS.get(db_row["scientific_name"], ()):
        return f"row {line}: variant {variant!r} is not valid for {db_row['scientific_name']}"
    return None


def _notes(record: dict[str, str]) -> str:
    parts = [
        f"reviewer: {record['reviewer']}" if record["reviewer"] else "",
        f"pick: {record['pick']}",
        record["notes"],
    ]
    return " | ".join(part for part in parts if part)


def _plan_rows(
    conn: sqlite3.Connection, decisions: list[dict[str, str]], counts: Counter[str],
    problems: list[str],
) -> list[tuple[dict[str, str], sqlite3.Row, str | None]]:
    """Validate rows and resolve slot conflicts. Returns (record, db row, slot) to apply."""
    valid: list[tuple[dict[str, str], sqlite3.Row, str | None]] = []
    for record in decisions:
        image_id = int(record["image_id"]) if record["image_id"].isdigit() else -1
        db_row = conn.execute(
            """
            SELECT i.id, i.species_id, i.file_name, s.scientific_name,
                   COALESCE(r.status, 'pending') AS status
            FROM images i JOIN species s ON s.id = i.species_id
            LEFT JOIN image_reviews r ON r.image_id = i.id
            WHERE i.id = ?
            """,
            (image_id,),
        ).fetchone()
        problem = validate_decision(record, db_row)
        if problem:
            problems.append(problem)
            counts["rows not applied"] += 1
        elif record["decision"] == "unsure":
            counts["unsure (ignored)"] += 1
        else:
            slot = record["slot"] if record["decision"] == "approve" and record["slot"] else None
            valid.append((record, db_row, slot))

    # One image per (species, slot): the first row in the sheet wins within the sheet.
    claimed: dict[tuple[int, str], str] = {}
    accepted: list[tuple[dict[str, str], sqlite3.Row, str | None]] = []
    for record, db_row, slot in valid:
        key = (db_row["species_id"], slot or "")
        if slot and key in claimed:
            problems.append(
                f"row {record['line']}: slot {slot} of {db_row['scientific_name']} is already "
                f"given to {claimed[key]} in this sheet"
            )
            counts["rows not applied"] += 1
            continue
        if slot:
            claimed[key] = db_row["file_name"]
        accepted.append((record, db_row, slot))

    # A slot may also be held by an image the sheet does not touch; drop rows until stable
    # (a slot freed by a row in the sheet, e.g. swapping A and B, is fine).
    changed = True
    while changed:
        changed = False
        touched = {db_row["id"] for _, db_row, _ in accepted}
        for entry in list(accepted):
            record, db_row, slot = entry
            if not slot:
                continue
            holder = conn.execute(
                "SELECT id, file_name FROM images "
                "WHERE species_id = ? AND photo_slot = ? AND id != ?",
                (db_row["species_id"], slot, db_row["id"]),
            ).fetchone()
            if holder and holder["id"] not in touched:
                problems.append(
                    f"row {record['line']}: slot {slot} of {db_row['scientific_name']} is already "
                    f"held by {holder['file_name']} (not changed by this sheet)"
                )
                counts["rows not applied"] += 1
                accepted.remove(entry)
                changed = True
    return accepted


def apply_decisions(
    conn: sqlite3.Connection, decisions: list[dict[str, str]], dry_run: bool
) -> tuple[Counter[str], list[str], list[str]]:
    """Apply validated picks in one transaction.

    Returns (counts, problems, shortfalls); shortfalls describe the state *after* the picks,
    so a dry run shows what the result would be.
    """
    counts: Counter[str] = Counter()
    problems: list[str] = []
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    conn.execute("BEGIN")
    try:
        plan = _plan_rows(conn, decisions, counts, problems)
        for _, db_row, _ in plan:  # free all affected slots first so swaps work
            conn.execute("UPDATE images SET photo_slot = NULL WHERE id = ?", (db_row["id"],))
        for record, db_row, slot in plan:
            status = "approved" if record["decision"] == "approve" else "rejected"
            if db_row["status"] not in ("pending", status):
                counts["changed from earlier decision"] += 1
            conn.execute(
                """
                INSERT INTO image_reviews (image_id, status, reviewer_notes, reviewed_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(image_id) DO UPDATE SET status = excluded.status,
                    reviewer_notes = excluded.reviewer_notes, reviewed_at = excluded.reviewed_at
                """,
                (db_row["id"], status, _notes(record), now),
            )
            conn.execute("UPDATE images SET photo_slot = ? WHERE id = ?", (slot, db_row["id"]))
            variant = record["variant_is"].lower()
            if variant:
                conn.execute(
                    "UPDATE images SET variant = ?, variant_basis = 'reviewed' WHERE id = ?",
                    (variant, db_row["id"]),
                )
                counts["variant corrected"] += 1
            counts[status] += 1
        shortfalls = progress_report(conn)
        conn.execute("ROLLBACK" if dry_run else "COMMIT")
    except sqlite3.Error:
        conn.execute("ROLLBACK")
        raise
    return counts, problems, shortfalls


def progress_report(conn: sqlite3.Connection) -> list[str]:
    """Per-species shortfalls of approved photos (count and teaching variants)."""
    approved: dict[str, list[sqlite3.Row]] = defaultdict(list)
    for row in conn.execute(
        """
        SELECT s.scientific_name, i.variant
        FROM image_reviews r JOIN images i ON i.id = r.image_id
        JOIN species s ON s.id = i.species_id
        WHERE r.status = 'approved'
        """
    ):
        approved[row["scientific_name"]].append(row)
    shortfalls: list[str] = []
    for (name,) in conn.execute("SELECT scientific_name FROM species ORDER BY id"):
        rows = approved.get(name, [])
        needs = [f"{TARGET_PER_SPECIES - len(rows)} more"] if len(rows) < TARGET_PER_SPECIES else []
        for variant in ALLOWED_VARIANTS.get(name, ()):
            if not any(row["variant"] == variant for row in rows):
                needs.append(f"no approved {variant}")
        if needs:
            shortfalls.append(f"{name}: {len(rows)} approved; needs " + ", ".join(needs))
    return shortfalls


def run_import(path: Path, dry_run: bool) -> int:
    if not path.is_file():
        LOGGER.error("Review sheet not found: %s", path)
        return 2
    try:
        decisions, problems = read_decisions(path)
    except (OSError, ValueError) as error:
        LOGGER.error("%s", error)
        return 2
    try:
        conn = _open(DB_PATH)
    except (FileNotFoundError, sqlite3.Error) as error:
        LOGGER.error("%s", error)
        return 2
    try:
        if not dry_run and decisions:
            BACKUP_DIR.mkdir(parents=True, exist_ok=True)
            stamp = f"{datetime.now():%Y%m%dT%H%M%S}"
            backup = BACKUP_DIR / f"fishfinder_before_review_{stamp}.sqlite3"
            shutil.copy2(DB_PATH, backup)
            print(f"Database backed up to: {backup}")
        counts, apply_problems, shortfalls = apply_decisions(conn, decisions, dry_run)
        problems += apply_problems
    except sqlite3.Error as error:
        LOGGER.error("Import failed and was rolled back: %s", error)
        return 1
    finally:
        conn.close()

    print("\n" + "=" * 72)
    print("REVIEW IMPORT" + (" (DRY RUN - nothing written)" if dry_run else ""))
    print("=" * 72)
    print(f"Rows with a pick: {len(decisions)}")
    for label, number in sorted(counts.items()):
        print(f"  {label}: {number}")
    if problems:
        print(f"Rows NOT applied ({len(problems)}):")
        for problem in problems[:40]:
            print(f"  - {problem}")
        if len(problems) > 40:
            print(f"  ... and {len(problems) - 40} more")
    if dry_run:
        print("Run again without --dry-run to apply. The list below is the state AFTER these picks.")
    print(f"\nSpecies still short of {TARGET_PER_SPECIES} approved photos "
          f"(or a variant): {len(shortfalls)}")
    for line in shortfalls:
        print(f"  - {line}")
    print("=" * 72)
    return 1 if problems else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Review kit: book, sheet, import.")
    sub = parser.add_subparsers(dest="command", required=True)
    export = sub.add_parser("export", help="write the review book (PDF) and the fill-in sheet")
    export.add_argument("--force", action="store_true", help="overwrite an existing sheet")
    export.add_argument("--out", type=Path, default=SHEET_PATH, help="sheet path")
    export.add_argument("--no-book", action="store_true", help="skip the picture book")
    export.add_argument("--book", type=Path, default=BOOK_PATH, help="picture book path")
    export.add_argument("--species", nargs="+", metavar="NAME",
                        help="only these species (e.g. a short extra round of review)")
    export.add_argument("--only-pending", action="store_true",
                        help="only photos that have not been reviewed yet")
    imp = sub.add_parser("import", help="apply a filled-in sheet to the database")
    imp.add_argument("file", nargs="?", type=Path, default=SHEET_PATH)
    imp.add_argument("--dry-run", action="store_true", help="validate and report, change nothing")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)
    configure_logging(args.verbose)
    if args.command == "export":
        return run_export(
            args.force, args.out, None if args.no_book else args.book, args.species,
            args.only_pending,
        )
    return run_import(args.file, args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
