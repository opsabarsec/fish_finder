"""Card content: species, habitats and photo selection, read from the SQLite database.

Rendering lives in ``card_render``; this module only decides *what* goes on each card.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

# English habitat labels used on the cards (the rules call them "environment cards").
HABITAT_LABELS_EN = {
    "rocks": "Rocky shores",
    "posidonia": "Posidonia meadows",
    "sandy_bottoms": "Sandy bottoms",
    "open_water": "Open water",
}
PHOTOS_PER_SPECIES = 3
# Habitat points H for a photo placed in its primary habitat (rules; spreadsheet sheet "Habitat").
HABITAT_POINTS = {"rocks": 1, "posidonia": 3, "sandy_bottoms": 2, "open_water": 2}
# Order of the environment cards, as in the rules.
HABITAT_ORDER = ("rocks", "posidonia", "sandy_bottoms", "open_water")


@dataclass(frozen=True)
class Habitat:
    code: str
    name_en: str
    name_it: str
    association: str  # primary | secondary | unclassified


@dataclass(frozen=True)
class SpeciesInfo:
    species_id: int
    scientific_name: str
    name_it: str
    name_en: str
    name_fr: str
    habitats: tuple[Habitat, ...]
    variants: tuple[str, ...] = ()

    @property
    def primary(self) -> Habitat | None:
        return next((h for h in self.habitats if h.association == "primary"), None)

    @property
    def others(self) -> tuple[Habitat, ...]:
        return tuple(h for h in self.habitats if h.association != "primary")


@dataclass(frozen=True)
class ImageRow:
    image_id: int
    species_id: int
    path: Path
    status: str  # pending | approved | rejected
    variant: str | None
    photo_slot: str | None
    width: int
    height: int
    photographer: str
    licence: str
    source_name: str
    flags: str


@dataclass
class PhotoCard:
    species: SpeciesInfo
    image: ImageRow
    number: int  # 1..PHOTOS_PER_SPECIES within the species

    @property
    def pending(self) -> bool:
        return self.image.status != "approved"


@dataclass
class SelectionReport:
    cards: list[PhotoCard] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def qr_payload(species: SpeciesInfo) -> str:
    """Plain text a phone shows after scanning: the same facts as the name card.

    Kept short on purpose: fewer characters means a lower QR version, bigger modules and
    more reliable scanning on a card-sized code.
    """
    primary = species.primary
    habitats = ([f"{primary.name_en} (main)"] if primary else []) + [
        h.name_en for h in species.others
    ]
    lines = [
        species.scientific_name,
        f"{species.name_it} / {species.name_en} / {species.name_fr}",
        ", ".join(habitats),
    ]
    return "\n".join(lines)


def load_species(
    conn: sqlite3.Connection, variants: dict[str, tuple[str, ...]]
) -> list[SpeciesInfo]:
    habitats: dict[int, list[Habitat]] = {}
    for row in conn.execute(
        """
        SELECT sh.species_id, h.code, h.name_it, sh.association
        FROM species_habitats sh JOIN habitats h ON h.id = sh.habitat_id
        ORDER BY sh.species_id, sh.association = 'primary' DESC, h.id
        """
    ):
        habitats.setdefault(row["species_id"], []).append(
            Habitat(
                code=row["code"],
                name_en=HABITAT_LABELS_EN.get(row["code"], row["code"]),
                name_it=row["name_it"] or "",
                association=row["association"],
            )
        )
    return [
        SpeciesInfo(
            species_id=row["id"],
            scientific_name=row["scientific_name"],
            name_it=row["common_name_it"] or "",
            name_en=row["common_name_en"] or "",
            name_fr=row["common_name_fr"] or "",
            habitats=tuple(habitats.get(row["id"], [])),
            variants=variants.get(row["scientific_name"], ()),
        )
        for row in conn.execute("SELECT * FROM species ORDER BY id")
    ]


def load_images(conn: sqlite3.Connection, base_dir: Path) -> list[ImageRow]:
    rows = conn.execute(
        """
        SELECT i.id, i.species_id, i.local_path, i.variant, i.photo_slot, i.width, i.height,
               i.photographer, i.source_name, i.flags,
               COALESCE(l.license_name, '') AS licence,
               COALESCE(r.status, 'pending') AS status
        FROM images i
        LEFT JOIN licenses l ON l.id = i.license_id
        LEFT JOIN image_reviews r ON r.image_id = i.id
        """
    )
    return [
        ImageRow(
            image_id=row["id"],
            species_id=row["species_id"],
            path=base_dir / row["local_path"],
            status=row["status"],
            variant=row["variant"],
            photo_slot=row["photo_slot"],
            width=row["width"] or 0,
            height=row["height"] or 0,
            photographer=row["photographer"] or "",
            licence=row["licence"],
            source_name=row["source_name"],
            flags=row["flags"] or "",
        )
        for row in rows
    ]


def quality_score(image: ImageRow) -> float:
    """Heuristic for picking among unreviewed photos; a human still has to review them."""
    score = min(image.width * image.height / 1_000_000, 6.0)
    flags = image.flags
    if "species-not-in-text" in flags:
        score -= 3.0
    if "multi-species-title" in flags:
        score -= 2.0
    if "captive" in flags:
        score -= 4.0
    if "variant-assumed" in flags:
        score -= 1.0
    return score


def _rank(image: ImageRow, chosen: list[ImageRow]) -> tuple[int, float]:
    """Sort key (higher is better): reviewed first, then quality, then photographer variety."""
    approved = 1 if image.status == "approved" else 0
    # Reviewer picks beat the heuristic: slot A first, then B, then C.
    slot_bonus = {"A": 30.0, "B": 20.0, "C": 10.0}.get(image.photo_slot or "", 0.0)
    repeat = sum(
        1 for other in chosen if other.photographer and other.photographer == image.photographer
    )
    return approved, quality_score(image) + slot_bonus - 2.0 * repeat


def select_for_species(
    species: SpeciesInfo, images: list[ImageRow], include_pending: bool, count: int
) -> tuple[list[ImageRow], list[str]]:
    """Choose ``count`` photos: one per teaching variant first, then the best remaining."""
    pool = [
        image for image in images
        if image.species_id == species.species_id
        and image.status != "rejected"
        and (include_pending or image.status == "approved")
        and image.path.is_file()
    ]
    chosen: list[ImageRow] = []
    problems: list[str] = []

    for variant in species.variants:
        candidates = [image for image in pool if image.variant == variant and image not in chosen]
        if candidates:
            chosen.append(max(candidates, key=lambda image: _rank(image, chosen)))
        else:
            problems.append(f"{species.scientific_name}: no {variant!r} photo available")

    while len(chosen) < count:
        candidates = [image for image in pool if image not in chosen]
        if not candidates:
            break
        chosen.append(max(candidates, key=lambda image: _rank(image, chosen)))

    if len(chosen) < count:
        problems.append(f"{species.scientific_name}: only {len(chosen)} of {count} photos")
    return chosen[:count], problems


def select_photo_cards(
    species_list: list[SpeciesInfo],
    images: list[ImageRow],
    include_pending: bool,
    count: int = PHOTOS_PER_SPECIES,
) -> SelectionReport:
    report = SelectionReport()
    for species in species_list:
        chosen, problems = select_for_species(species, images, include_pending, count)
        report.problems.extend(problems)
        # Variants first in a stable order, so a species' cards read consistently.
        for number, image in enumerate(chosen, start=1):
            report.cards.append(PhotoCard(species=species, image=image, number=number))
    return report


@dataclass(frozen=True)
class HabitatCard:
    """One environment card: front = illustration, back = list of associated species."""

    code: str
    name_en: str
    name_it: str
    description: str
    points: int
    primary: tuple[str, ...]  # species whose primary habitat this is (score H)
    secondary: tuple[str, ...]  # species that may also be placed here (score +1)


def load_habitat_cards(conn: sqlite3.Connection) -> list[HabitatCard]:
    """Environment cards with their species lists, from the database associations."""
    cards: list[HabitatCard] = []
    habitats = {row["code"]: row for row in conn.execute("SELECT * FROM habitats")}
    for code in HABITAT_ORDER:
        row = habitats.get(code)
        if row is None:
            continue
        lists: dict[str, list[str]] = {"primary": [], "secondary": []}
        for item in conn.execute(
            """
            SELECT s.scientific_name, sh.association
            FROM species_habitats sh JOIN species s ON s.id = sh.species_id
            WHERE sh.habitat_id = ? ORDER BY s.scientific_name
            """,
            (row["id"],),
        ):
            lists["primary" if item["association"] == "primary" else "secondary"].append(
                item["scientific_name"]
            )
        cards.append(
            HabitatCard(
                code=code,
                name_en=HABITAT_LABELS_EN.get(code, code),
                name_it=row["name_it"] or "",
                description=row["description_en"] or "",
                points=HABITAT_POINTS[code],
                primary=tuple(lists["primary"]),
                secondary=tuple(lists["secondary"]),
            )
        )
    return cards
