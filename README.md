# Fishfinder: Mediterranean fish card game

Fishfinder collects, reviews and prints everything for an educational card game about
Mediterranean shallow-water fish. Players identify a fish from a photograph, match it to its
scientific name, and place it in the right environment.

![Card back](fish_game/images/Mediterranean%20Snorkel%20Card.png)

*The card back (`fish_game/images/Mediterranean Snorkel Card.png`): a cyan-blue design with a large
white snorkelling mask and snorkel. Every card in the game uses it as its back, and the photo cards
add a QR code in the lower-right corner.*

**Contents**

1. [The game in brief](#the-game-in-brief)
2. [The cards](#the-cards)
3. [Quick start](#quick-start)
4. [Workflow from photos to printed cards](#workflow-from-photos-to-printed-cards)
5. [Printing the cards](#printing-the-cards)
6. [Reviewing photos with other people](#reviewing-photos-with-other-people)
7. [Where the data comes from](#where-the-data-comes-from)
8. [Project layout](#project-layout)
9. [What is stored in git](#what-is-stored-in-git)
10. [Command reference](#command-reference)
11. [Tests, troubleshooting and credits](#tests-troubleshooting-and-credits)

---

## The game in brief

30 species of fish that a snorkeller can meet along the Mediterranean coast. Each turn a player:

1. turns over a **photo card**, identifies the fish, and matches it to the **name card** with the
   right scientific name (*species guess*);
2. places the photo under an **environment card**: Rocky shores, Posidonia meadows, Sandy bottoms or
   Open water (*environment guess*);
3. **checks** both answers by scanning the QR code on the back of the photo card, or by reading the
   species list on the back of the environment card.

Name cards show **names only**, never the habitat, so the two guesses stay independent.

**Scoring per photo:** `E + I + habitat points`. E is how often the fish is met (1 very common to 4
uncommon), I is how hard it is to recognise (1 very easy to 4 difficult). The primary habitat gives H
points (Rocky shores 1, Sandy bottoms 2, Open water 2, Posidonia 3), a valid secondary habitat gives
+1, an unrelated habitat 0. The second and third photo of a species give +2 each. Two teaching
bonuses (+3 each) reward recognising that adult and juvenile *Chromis chromis*, and male and female
*Coris julis*, are the same species.

The full rules are in three languages, one A4 page each:

- `fish_game/Rules_Mediterranean_Fish_Game_EN_A4.pdf`
- `fish_game/Regolamento_Pesci_Mediterraneo_IT_A4.pdf`
- `fish_game/Regles_Poissons_Mediterranee_FR_A4.pdf`

## The cards

124 cards in total, all printed double-sided:

| Cards | Count | Front | Back |
| --- | --- | --- | --- |
| **Name cards** | 30 (one per species) | Latin name large, then English, French and Italian names. No habitat. | Card back |
| **Photo cards** | 90 (3 per species) | A real photograph with a small photographer credit | Card back + **QR code** (names and habitats) |
| **Environment cards** | 4 | Illustration, name (Italian/English) and the habitat points | The hidden list of species that belong to that habitat |

The three photos of a species are meant to be genuinely different: **A** a clear side view,
**B** behaviour or the fish in its habitat, **C** a detail or a colour/size variation. *Chromis
chromis* (adult and juvenile) and *Coris julis* and *Thalassoma pavo* (male and female) are one species each, with both
variants among their three photos.

Sheets as printed (US Letter, 2 columns × 4 rows of 85.7 × 59.1 mm cards; odd PDF pages are fronts,
even pages the matching backs, with the columns mirrored for duplex printing):

| Photo cards, front | Photo cards, back with QR |
| --- | --- |
| ![Photo card fronts](docs/images/sheet_photo_fronts.jpg) | ![Photo card backs](docs/images/sheet_photo_backs_qr.jpg) |

| Name cards | Environment cards (front, then back) |
| --- | --- |
| ![Name cards](docs/images/sheet_name_cards.jpg) | ![Environment fronts](docs/images/sheet_environment_fronts.jpg) ![Environment backs](docs/images/sheet_environment_backs.jpg) |

*Images in `docs/images/` are snapshots of the PDFs in `fish_game/print/`. The latin name beside each
card is in the page margin and is cut away after printing; it is there so that front and back sheets
can be checked against each other.*

## Quick start

Python 3.10 or newer. From the project root:

```powershell
python -m pip install -e ".[dev]"
```

The scraper identifies itself to Wikimedia and iNaturalist with a contact address. Put yours once in
a `.env` file in the project root (it is git-ignored; `.env.example` shows the format):

```
FISHFINDER_CONTACT=you@example.org
```

Precedence: `--contact`, then the `FISHFINDER_CONTACT` environment variable, then `.env`.

The whole pipeline, in order:

```powershell
python main.py database                         # 1. reference data from the spreadsheet
python main.py scrape --dry-run                 # 2. preview candidate photos (nothing is written)
python main.py all                              # 3. download photos, then import them
python main.py review export                    # 4. review book + sheet for reviewers
python main.py review import --dry-run          # 5. check the filled sheet, then run it without --dry-run
python main.py cards                            # 6. printable cards (PDF)
python main.py rules                            # 7. rules sheets in EN / IT / FR (PDF)
python main.py cheatsheets                      # 8. species cheat sheets (PDF, study aid)
```

Every long command shows a progress bar and ends with a plain-text report of what it did.

## Workflow from photos to printed cards

### 1. The spreadsheet is the source of truth

`Mediterranean_Fish_Game_Master_Database.xlsx` holds the 30 species, their Italian/English/French
names, the habitat associations (primary and secondary), the game values, the recognition clues and
the card inventory. `python main.py database` reads it and prints any **data problems that need a
human decision**. It never guesses habitats. The importer uses the `Specie` sheet; the `Habitat`
sheet is only compared with it, and differences are listed (see `report.md`).

### 2. Collect candidate photos

```powershell
python main.py scrape --dry-run --species "Chromis chromis" "Sparus aurata"   # preview
python main.py scrape --species "Chromis chromis"                             # a few first
python main.py scrape                                                         # all 30 species
```

- **Wikimedia Commons** is queried first through its API, restricted to each species' own category.
  **iNaturalist** (research-grade, non-captive observations, with its sex and life-stage
  annotations for the teaching variants) is asked only when Commons cannot fill a target.
- Defaults: 8 candidates per species (5 per variant for the two teaching species). Options:
  `--pool-size N` (total wanted), `--sources commons inaturalist`, `--no-noncommercial`,
  `--delay SECONDS`, `--verbose`.
- Photos are saved as `retrieved/images/<Scientific_name>/<species>_<variant>_<id>.<ext>`. The
  manifest `retrieved/metadata/image_manifest.csv` (and `.json`) is rewritten after every image, so an
  interrupted run loses nothing. Re-running only tops up what is missing and never overwrites a file.
- Candidate filters: JPEG/PNG/WebP at least 1200 px on the long side and 700 px on the short side,
  decodable and with matching content type, no food/market/drawing keywords, a usable author for
  attribution, duplicates removed by checksum. Captive animals, multi-species titles, photos that do
  not name the species and portrait-format photos are flagged or ranked lower.
- Everything starts as `pending`. The scraper never approves anything.

### 3. Add your own photos

Put a JPEG, PNG or WebP (long side at least 1200 px) into `retrieved/images/<Scientific_name>/` and run:

```powershell
python main.py add-photos --species "Boops boops" --credit "Your Name"
python main.py database
```

Your files are never renamed, moved or overwritten.

### 4. Import into the database

```powershell
python main.py database          # safe to repeat
```

Importing refreshes source and licence data but **never overwrites review work** (status, slot,
variant corrections). Unknown species, missing files and unsafe paths are reported, not hidden. The
schema is versioned (currently v2); a migration copies the database to `db/backups/` first.

### 5. Review: choose the 3 best photos per species

```powershell
python main.py review export
```

writes `retrieved/review/review_book.pdf` (one page per species, all candidates side by side with a
big `#number`) and `retrieved/review/image_review_sheet.xlsx` (one row per photo, one drop-down).
Reviewers pick `A-profile`, `B-habitat`, `C-detail`, `spare`, `reject` or `unsure`. The review is about
**identity and picture quality**; licences are not checked (the game is for personal use only).
See [Reviewing photos with other people](#reviewing-photos-with-other-people).

```powershell
python main.py review import --dry-run      # validate and preview
python main.py review import                # apply (the database is backed up first)
```

A short extra round for one species, for example after collecting more candidates:

```powershell
python main.py scrape --species "Sparus aurata" --pool-size 24
python main.py review export --species "Sparus aurata" --only-pending --out retrieved/review/extra_sheet.xlsx --book retrieved/review/extra_book.pdf
```

### 6. Print the cards

```powershell
python main.py cards                   # final: approved photos only, in the reviewer's A, B, C order
python main.py cards --include-pending # draft: also unreviewed photos, marked DRAFT in the margin
```

See [Printing the cards](#printing-the-cards).

### 7. Rules sheets

```powershell
python main.py rules               # English, Italian and French
python main.py rules --lang fr     # one language
```

The text of all three languages is in `src/helpers/rules_text.py` and describes the cards exactly as
printed. **Change the three languages together.** The previous English and Italian PDFs are kept in
`legacy/rules_before_update/`.

## Printing the cards

`python main.py cards` writes two PDFs to `fish_game/print/`:

- `photo_cards.pdf`: the 90 photo cards, followed by the 4 environment cards (24 pages).
- `name_cards.pdf`: the 30 name cards (8 pages).

How to print them:

1. Print **duplex, flipping on the long edge**, at **100% scale** (not "fit to page").
2. Print **one test sheet first** and hold it against the light: the card on the back must sit exactly
   behind its front. Thin grey cut lines mark every card.
3. The photo-card QR code decodes to text such as
   `Sparus aurata / Orata / Gilthead seabream / Daurade royale / Posidonia meadows (main), Rocky shores`.
   Scan one with a phone before printing everything.

Layout details: the grid is measured from `fish_game/images/printout.jpg` (US Letter). `--page a4`
keeps the same card size, centred on A4. Other options: `--per-species N`, `--no-credit` (hide the
photographer strip), `--no-cut-lines`, `--no-habitat-cards`, `--out FOLDER`.

![Print layout](fish_game/images/printout.jpg)

*The layout template (`fish_game/images/printout.jpg`): 2 columns × 4 rows of rounded placeholders.*

## Reviewing photos with other people

The kit is meant for a shared Google Drive folder:

1. `python main.py review export`, then upload `retrieved/images/`, the review book and the sheet to
   one Drive folder (open the xlsx with Google Sheets and *Save as Google Sheets*).
2. Share the images and the book as **Viewer** and the sheet as **Editor**, with named people only.
3. Reviewers follow `retrieved/review/reviewing_guidelines.md`: look at a species page in the book,
   then choose one `pick` per photo in the sheet. Split the species between reviewers.
4. Download the sheet as `.xlsx` into `retrieved/review/` and run the import (dry run first). The
   import reports any species still missing a photo or a variant, and conflicts on a slot.

The review rules enforced on import: an `A`, `B` or `C` slot can be used once per species, picks are
validated, the database is backed up first, and re-importing is safe (the latest pick wins).

## Where the data comes from

- **Species, names, habitats and game values:** the master spreadsheet. Habitat names on the cards
  follow the rules (Rocky shores, Posidonia meadows, Sandy bottoms, Open water).
- **Photographs:** Wikimedia Commons and iNaturalist, plus your own photos. For every image the
  database keeps the source page, the original URL, the photographer, the credit text and the
  licence. Accepted licences: CC0, public domain, CC BY, CC BY-SA, and (from iNaturalist) CC BY-NC and
  CC BY-NC-SA. NoDerivatives and unknown licences are rejected. This is a metadata check, **not legal
  advice**.
- **The game is for personal use.** The photographer credit is printed on every photo card. Do not
  distribute the cards, or use the photos in other ways, without checking each photo's licence first.
  Photos you add yourself are labelled "User-provided".

## Project layout

```text
main.py                       the one entry point (orchestrator)
Mediterranean_Fish_Game_Master_Database.xlsx    species / habitat source of truth
src/
  scrape_fish_photos.py       photo collection
  add_local_photos.py         registers photos you added by hand
  create_database.py          SQLite schema, migrations, import
  fishfinder_species.py       reads the spreadsheet
  review_sheet.py             review book + sheet export, import of picks
  make_cards.py               printable card PDFs
  make_rules.py               rules sheets (EN, IT, FR)
  helpers/                    config, commons_api, inaturalist, candidates, licensing, images,
                              manifest, progress, review_book, card_data, card_layout,
                              card_render, card_art, rules_text, text
tests/                        pytest suite
fish_game/
  images/                     card back template and print layout
  print/                      the printable card PDFs (generated)
  Rules_*.pdf, Regol*.pdf, Regles_*.pdf     rules sheets
retrieved/
  images/<Scientific_name>/   the photos (not in git)
  metadata/                   image manifest (CSV and JSON)
  review/                     review sheets and reviewing_guidelines.md
db/                           SQLite database and backups (not in git)
docs/images/                  previews used in this README
legacy/                       superseded code and earlier rules sheets, for reference only
report.md                     report on the first collection run
AGENTS.md                     instructions for coding agents working in this repository
```

## What is stored in git

Tracked: the code, tests, docs, the master spreadsheet, the manifests, the review sheets and
guidelines, the rules sheets, the card back and layout images, and the printable PDFs in
`fish_game/print/`.

Not tracked (see `.gitignore`), and why:

- `retrieved/images/` (about 850 MB of third-party photos) and `db/` (the database and backups);
- `retrieved/review/*.pdf` (review books: generated, and full of third-party thumbnails);
- `.env` (your contact address) and `.claude/` (local assistant settings).

The printable PDFs are large (about 23 MB). Commit a new version only when the cards really changed.
Your own photos live only in `retrieved/images/`: back that folder up separately.

## Command reference

| Command | What it does | Main options |
| --- | --- | --- |
| `python main.py database` | create or update the database, seed it from the spreadsheet, import the manifest | |
| `python main.py scrape` | collect candidate photos | `--dry-run`, `--species`, `--pool-size`, `--sources`, `--no-noncommercial`, `--contact`, `--delay`, `--verbose` |
| `python main.py add-photos` | register photos you added by hand | `--species`, `--credit`, `--licence` |
| `python main.py all` | scrape, then import into the database | same options as `scrape` |
| `python main.py review export` | review book (PDF) and fill-in sheet (xlsx) | `--force`, `--out`, `--book`, `--no-book`, `--species`, `--only-pending` |
| `python main.py review import [FILE]` | apply a filled sheet | `--dry-run` |
| `python main.py cards` | photo, name and environment cards (PDF) | `--include-pending`, `--page a4`, `--per-species`, `--no-credit`, `--no-cut-lines`, `--no-habitat-cards`, `--out` |
| `python main.py rules` | rules sheets in three languages (PDF) | `--lang` (en, it or fr) |

## Tests, troubleshooting and credits

```powershell
python -m pytest
python -m ruff check .
```

**Troubleshooting**

- *"A real contact email is required"*: set `FISHFINDER_CONTACT` in `.env` or pass `--contact`.
- *"No photos to print"*: no photo is approved yet; run the review import, or use `--include-pending`.
- *The review sheet will not export*: it already exists and may hold reviewers' work; use `--force`
  to replace it or `--out` for a new file.
- *A PDF cannot be written*: close it in your PDF viewer and run the command again.
- *The QR code does not scan*: print at 100% scale on a good printer; the code is about 21 mm wide.
- *Slot conflict on import*: a slot A, B or C can be held by only one photo per species; free it
  first, or give that photo another slot.

**Credits.** Photographs are by their photographers, from Wikimedia Commons and iNaturalist, and by the
owner; each card front carries the credit. Habitat and species information comes from the master
spreadsheet; its sources are listed in its `Regole e fonti` sheet. Always check taxonomy and local
common names before a definitive print.
