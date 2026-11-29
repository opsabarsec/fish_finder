"""
Create and populate the local Fishfinder SQLite database.

Expected project layout:
    fishfinder/
        pyproject.toml
        create_database.py
        retrieved/
            metadata/
                image_manifest.csv
        db/                     # created automatically
            fishfinder.sqlite3

Run from the project root:
    python create_database.py

The script is idempotent: running it again updates matching records rather
than creating duplicate species, images, licences, or habitats.
"""

from __future__ import annotations

import csv
import sqlite3
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
DB_DIR = BASE_DIR / "db"
DB_PATH = DB_DIR / "fishfinder.sqlite3"
MANIFEST_PATH = BASE_DIR / "retrieved" / "metadata" / "image_manifest.csv"

SPECIES = [
    ("Sparus aurata", "Orata", "Gilthead seabream", "Daurade royale"),
    ("Oblada melanura", "Occhiata", "Saddled seabream", "Oblade"),
    ("Dicentrarchus labrax", "Branzino (spigola)", "European seabass", "Bar européen (loup)"),
    ("Chromis chromis", "Castagnola", "Damselfish", "Castagnole"),
    ("Coris julis", "Donzella", "Mediterranean rainbow wrasse", "Girelle"),
    ("Diplodus sargus", "Sarago maggiore", "White seabream", "Sar commun"),
    ("Diplodus vulgaris", "Sarago fasciato", "Common two-banded seabream", "Sar à deux bandes"),
    ("Diplodus annularis", "Sarago sparaglione", "Annular seabream", "Sparaillon"),
    ("Diplodus puntazzo", "Sarago pizzuto", "Sharpsnout seabream", "Sar à museau pointu"),
    ("Sarpa salpa", "Salpa", "Salema", "Saupe"),
    ("Boops boops", "Boga", "Bogue", "Bogue"),
    ("Mullus surmuletus", "Triglia di scoglio", "Striped red mullet", "Rouget de roche"),
    ("Serranus cabrilla", "Sciarrano", "Comber", "Serran chevrette"),
    ("Serranus scriba", "Perchia (sciarrano scritto)", "Painted comber", "Serran écriture"),
    ("Thalassoma pavo", "Donzella pavonina", "Ornate wrasse", "Girelle-paon"),
    ("Symphodus tinca", "Tordo pavone", "East Atlantic peacock wrasse", "Crénilabre paon"),
    ("Symphodus mediterraneus", "Tordo mediterraneo", "Axillary wrasse", "Crénilabre méditerranéen"),
    ("Chelon labrosus", "Cefalo bosega", "Thicklip grey mullet", "Mulet lippu"),
    ("Atherina boyeri", "Latterino", "Big-scale sand smelt", "Athérine de Boyer"),
    ("Gobius auratus", "Ghiozzo dorato", "Golden goby", "Gobie doré"),
    ("Tripterygion tripteronotum", "Peperoncino", "Red-black triplefin", "Trip térygion rouge-noir"),
    ("Muraena helena", "Murena", "Mediterranean moray", "Murène"),
    ("Scorpaena porcus", "Scorfano nero", "Black scorpionfish", "Rascasse brune"),
    ("Epinephelus marginatus", "Cernia bruna", "Dusky grouper", "Mérou brun"),
    ("Dentex dentex", "Dentice", "Common dentex", "Denté commun"),
    ("Zeus faber", "Pesce San Pietro", "John Dory", "Saint-Pierre"),
    ("Pagellus erythrinus", "Pagello fragolino", "Common pandora", "Pageot commun"),
    ("Mullus barbatus", "Triglia di fango", "Red mullet", "Rouget de vase"),
    ("Mugil cephalus", "Cefalo comune", "Flathead grey mullet", "Mulet cabot"),
    ("Labrus merula", "Tordo nero", "Brown wrasse", "Labre merle"),
]

HABITATS = [
    ("rocks", "Rocce", "Rocky reefs and rocky shores"),
    ("posidonia", "Praterie di Posidonia", "Posidonia seagrass meadows"),
    ("sandy_bottoms", "Fondi sabbiosi", "Sandy and muddy bottoms"),
    ("open_water", "Acque libere", "Open water and water column"),
]

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS species (
    id INTEGER PRIMARY KEY,
    scientific_name TEXT NOT NULL UNIQUE,
    common_name_it TEXT,
    common_name_en TEXT,
    common_name_fr TEXT,
    notes TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS licenses (
    id INTEGER PRIMARY KEY,
    license_name TEXT NOT NULL UNIQUE,
    license_url TEXT,
    reuse_notes TEXT
);

CREATE TABLE IF NOT EXISTS habitats (
    id INTEGER PRIMARY KEY,
    code TEXT NOT NULL UNIQUE,
    name_it TEXT NOT NULL,
    description_en TEXT
);

CREATE TABLE IF NOT EXISTS species_habitats (
    species_id INTEGER NOT NULL REFERENCES species(id) ON DELETE CASCADE,
    habitat_id INTEGER NOT NULL REFERENCES habitats(id) ON DELETE CASCADE,
    association TEXT NOT NULL DEFAULT 'unclassified'
        CHECK (association IN ('primary', 'secondary', 'unclassified')),
    notes TEXT,
    PRIMARY KEY (species_id, habitat_id)
);

CREATE TABLE IF NOT EXISTS images (
    id INTEGER PRIMARY KEY,
    species_id INTEGER NOT NULL REFERENCES species(id) ON DELETE CASCADE,
    file_name TEXT NOT NULL,
    local_path TEXT NOT NULL UNIQUE,
    source_name TEXT NOT NULL DEFAULT 'Wikimedia Commons',
    source_page TEXT,
    original_image_url TEXT,
    photographer TEXT,
    credit_text TEXT,
    license_id INTEGER REFERENCES licenses(id),
    description TEXT,
    width INTEGER,
    height INTEGER,
    search_query TEXT,
    variant TEXT,
    downloaded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (species_id, file_name)
);

CREATE TABLE IF NOT EXISTS image_reviews (
    id INTEGER PRIMARY KEY,
    image_id INTEGER NOT NULL UNIQUE REFERENCES images(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'approved', 'rejected')),
    reviewer_notes TEXT,
    reviewed_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_images_species ON images(species_id);
CREATE INDEX IF NOT EXISTS idx_reviews_status ON image_reviews(status);
CREATE INDEX IF NOT EXISTS idx_species_habitats_habitat ON species_habitats(habitat_id);
"""


def upsert_seed_data(conn: sqlite3.Connection) -> None:
    for scientific, italian, english, french in SPECIES:
        conn.execute(
            """
            INSERT INTO species (
                scientific_name, common_name_it, common_name_en, common_name_fr
            )
            VALUES (?, ?, ?, ?)
            ON CONFLICT(scientific_name) DO UPDATE SET
                common_name_it = excluded.common_name_it,
                common_name_en = excluded.common_name_en,
                common_name_fr = excluded.common_name_fr
            """,
            (scientific, italian, english, french),
        )

    for code, name_it, description_en in HABITATS:
        conn.execute(
            """
            INSERT INTO habitats (code, name_it, description_en)
            VALUES (?, ?, ?)
            ON CONFLICT(code) DO UPDATE SET
                name_it = excluded.name_it,
                description_en = excluded.description_en
            """,
            (code, name_it, description_en),
        )


def get_or_create_license(
    conn: sqlite3.Connection, license_name: str, license_url: str | None
) -> int | None:
    if not license_name:
        return None

    conn.execute(
        """
        INSERT INTO licenses (license_name, license_url)
        VALUES (?, ?)
        ON CONFLICT(license_name) DO UPDATE SET
            license_url = COALESCE(excluded.license_url, licenses.license_url)
        """,
        (license_name, license_url or None),
    )
    row = conn.execute(
        "SELECT id FROM licenses WHERE license_name = ?", (license_name,)
    ).fetchone()
    return int(row["id"]) if row else None


def import_manifest(conn: sqlite3.Connection, manifest_path: Path) -> int:
    if not manifest_path.exists():
        print(f"No image manifest found at: {manifest_path}")
        print("Database created with the species and habitat reference data only.")
        return 0

    imported = 0

    with manifest_path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)

        for row in reader:
            scientific_name = (row.get("scientific_name") or "").strip()
            if not scientific_name:
                continue

            species = conn.execute(
                "SELECT id FROM species WHERE scientific_name = ?",
                (scientific_name,),
            ).fetchone()

            # Preserve unexpected species in the manifest rather than dropping them.
            if species is None:
                conn.execute(
                    "INSERT INTO species (scientific_name) VALUES (?)",
                    (scientific_name,),
                )
                species = conn.execute(
                    "SELECT id FROM species WHERE scientific_name = ?",
                    (scientific_name,),
                ).fetchone()

            license_name = (row.get("licence") or "").strip()
            license_url = (row.get("licence_url") or "").strip()
            license_id = get_or_create_license(
                conn, license_name, license_url
            )

            local_path = (row.get("local_path") or "").strip()
            file_name = (row.get("file_name") or "").strip()

            if not local_path or not file_name:
                continue

            conn.execute(
                """
                INSERT INTO images (
                    species_id, file_name, local_path, source_name,
                    source_page, original_image_url, photographer, credit_text,
                    license_id, description, width, height, search_query, variant
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(local_path) DO UPDATE SET
                    source_page = excluded.source_page,
                    original_image_url = excluded.original_image_url,
                    photographer = excluded.photographer,
                    credit_text = excluded.credit_text,
                    license_id = excluded.license_id,
                    description = excluded.description,
                    width = excluded.width,
                    height = excluded.height,
                    search_query = excluded.search_query,
                    variant = excluded.variant
                """,
                (
                    species["id"],
                    file_name,
                    local_path,
                    row.get("source_name") or "Wikimedia Commons",
                    row.get("source_page") or None,
                    row.get("original_image_url") or None,
                    row.get("photographer") or None,
                    row.get("credit") or None,
                    license_id,
                    row.get("description") or None,
                    _to_int(row.get("width")),
                    _to_int(row.get("height")),
                    row.get("search_query") or None,
                    _infer_variant(row.get("search_query", "")),
                ),
            )

            image = conn.execute(
                "SELECT id FROM images WHERE local_path = ?", (local_path,)
            ).fetchone()

            if image:
                conn.execute(
                    """
                    INSERT INTO image_reviews (image_id, status)
                    VALUES (?, 'pending')
                    ON CONFLICT(image_id) DO NOTHING
                    """,
                    (image["id"],),
                )

            imported += 1

    return imported


def _to_int(value: Any) -> int | None:
    try:
        return int(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _infer_variant(search_query: str) -> str | None:
    query = (search_query or "").lower()
    if "juvenile" in query:
        return "juvenile"
    if "adult" in query:
        return "adult"
    if "female" in query:
        return "female"
    if "male" in query:
        return "male"
    return None


def main() -> None:
    DB_DIR.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    try:
        conn.executescript(SCHEMA)
        upsert_seed_data(conn)
        imported = import_manifest(conn, MANIFEST_PATH)
        conn.commit()

        species_count = conn.execute(
            "SELECT COUNT(*) FROM species"
        ).fetchone()[0]
        habitat_count = conn.execute(
            "SELECT COUNT(*) FROM habitats"
        ).fetchone()[0]
        image_count = conn.execute(
            "SELECT COUNT(*) FROM images"
        ).fetchone()[0]

        print("\nFishfinder database ready")
        print(f"Database: {DB_PATH}")
        print(f"Species: {species_count}")
        print(f"Habitats: {habitat_count}")
        print(f"Images in database: {image_count}")
        print(f"Manifest rows processed: {imported}")

    finally:
        conn.close()


if __name__ == "__main__":
    main()
