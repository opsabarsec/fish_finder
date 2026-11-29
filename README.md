# Fishfinder

Tools for collecting, cataloguing and reviewing photographs of Mediterranean shallow-water
fish for an educational card game (30 species, IT/EN/FR names, 3 photos per species).

| File | Responsibility |
| --- | --- |
| `Mediterranean_Fish_Game_Master_Database.xlsx` | **Source of truth** for species, names, habitats, associations, photo briefs |
| `main.py` | Orchestrator: `scrape`, `database` or `all` sub-commands |
| `src/fishfinder_species.py` | Reads the spreadsheet (shared by both scripts) |
| `src/scrape_fish_photos.py` (+ `src/helpers/`) | Finds and downloads *candidate* images from Wikimedia Commons |
| `src/create_database.py` | Creates/migrates SQLite, seeds reference data, imports the scraper manifest |
| `tests/` | `pytest` suite |

Generated, git-ignored data: `retrieved/` (images + manifests) and `db/fishfinder.sqlite3`.

## Install

From the project root:

```powershell
python -m pip install -e ".[dev]"
```

## Workflow

### 1. Create the database (reference data only)

```powershell
python main.py database
```

Safe to run repeatedly. It prints a summary and a list of **spreadsheet problems that need
human curation** (it never guesses habitats):

- *Gobius auratus* has a species name instead of a habitat in "Habitat primario", so no
  primary habitat is stored for it.
- For 14 species the `Specie` and `Habitat` sheets disagree. The database uses the `Specie`
  sheet (primary + secondary); fix the spreadsheet and re-run to update.

### 2. Preview candidates (downloads nothing)

```powershell
python main.py scrape --contact you@example.org --dry-run --species "Chromis chromis" "Sparus aurata"
```

The contact address is sent in the HTTP `User-Agent` (Wikimedia API policy). Put it once in a
git-ignored `.env` file in the project root and omit `--contact`:

```
FISHFINDER_CONTACT=you@example.org
```

Precedence: `--contact`, then the `FISHFINDER_CONTACT` environment variable, then `.env`.

### 3. Download

```powershell
python main.py scrape --contact you@example.org --species "Chromis chromis"   # a few first
python main.py scrape --contact you@example.org                               # all 30
```

Options: `--pool-size N` (default 8 per species; 5 per variant for the two teaching species),
`--delay SECONDS` (default 1.5), `--verbose`.

Images are saved as `retrieved/images/<Scientific_name>/<species>_<variant>_<pageid>.<ext>`.
The manifest (`retrieved/metadata/image_manifest.csv` and `.json`) is rewritten atomically after
every image, so an interrupted run loses nothing. Re-running tops each pool up to its target;
files that exist without a manifest row are validated and adopted, never overwritten.

### 4. Import into the database

```powershell
python main.py database
```

Re-importing refreshes source/licence metadata but **never overwrites** review work
(`variant`, `photo_slot`, review status). Unknown species, missing files, unsafe paths and
rows without a licence are reported, not hidden.

### 5. Review (manual)

Every image starts as `pending`. Check species identity, quality and licence, then record the
decision in `image_reviews` (an `approved`/`rejected` status requires `reviewed_at`), and assign
`photo_slot` A/B/C in `images`.

## What the scraper filters

- **Source:** Wikimedia Commons MediaWiki API. Search is restricted to the species' Commons
  *category* (`incategory:`); a plain text search is only added if too few candidates are found
  and such results are flagged `identity-from-text-search`.
- **Licences:** CC0, public domain, CC BY, CC BY-SA (any version/port). NC/ND and unknown
  licences are rejected, as are non-free files and CC BY/BY-SA files without a usable author.
  This is a metadata check, **not legal advice**; attribution/ShareAlike obligations still apply.
- **Quality:** JPEG/PNG/WebP, long side ≥ 1200 px and short side ≥ 700 px, decodable with
  Pillow and content type matching. Files over 30 MB are fetched as a 2560 px thumbnail
  (flagged), the original URL is always recorded.
- **Content:** food, market, fishing, drawings and similar keywords are rejected; captive/farmed
  and multi-species images are flagged and ranked lower. Ranking spreads photographers.
- **Variants:** *Chromis chromis* adult/juvenile and *Coris julis* male/female stay one species.
  The variant is only **suggested by the search** (`variant_basis`); "adult" uses the plain
  category pool when no file says "adult" (`variant-assumed`). Confirm every variant at review.

The rejection counts for each search are logged, so the filters can be tuned.

## Tests and lint

```powershell
python -m pytest
python -m ruff check .
```

## Notes

- Do not approve an image until identity, quality and licence have been checked by a person.
- Printed distribution can carry different licence implications than private study.
- Back up `db/fishfinder.sqlite3` before manual bulk edits; schema migrations back it up
  automatically to `db/backups/`.

## Image sources

`python main.py scrape` queries Wikimedia Commons first and asks iNaturalist (research-grade
observations, photo-level licences, sex/life-stage annotations for variants) only when Commons cannot
fill a species' or variant's target. Options: `--sources commons inaturalist`, `--no-noncommercial`
to drop CC BY-NC / CC BY-NC-SA photos. The game is for personal use only, so NC licences are accepted by default.

## Printable cards

```powershell
python main.py cards --include-pending      # draft: also uses photos that are not approved yet
python main.py cards                         # final: approved photos only
```

Writes `fish_game/print/photo_cards.pdf` (90 cards: 3 photos per species) and
`fish_game/print/name_cards.pdf` (30 cards: latin name, EN/FR/IT names, no habitat, so players guess species and environment separately). The 4 environment cards (illustration front, hidden species list on the back) follow the photo cards in `photo_cards.pdf`. In both, odd pages are fronts and even pages the
matching backs (columns mirrored: print duplex, **flip on the long edge**, scale **100%**).

- Photo card back: the card-back template plus a **QR code** with the same facts as the matching
  name card (scientific name, IT/EN/FR names, habitats), so a disputed pairing can be checked by scanning.
- The latin name is printed in the page margin beside every card, on fronts and backs.
- Photo fronts carry a small photographer/licence credit strip (`--no-credit` to omit).
- Layout is measured from `fish_game/images/printout.jpg` (US Letter, 2 x 4 cards of 85.7 x 59.1 mm).
  `--page a4` keeps the same card size centred on A4.
- Cards using unapproved photos are marked DRAFT in the margin. Approve images (review decisions in
  the database) before the final print.

## Reviewing images together

```powershell
python main.py review export            # review_book.pdf + image_review_sheet.xlsx in retrieved/review/
python main.py review import --dry-run  # check a filled sheet downloaded from Google Sheets
python main.py review import            # apply the picks to the database (backup made first)
```

Reviewers look at `review_book.pdf` (one page per species, all candidates side by side) and fill one
drop-down per photo in the sheet: A-profile / B-habitat / C-detail (the 3 best, in order), spare,
reject, unsure. Licences are not part of the review. `python main.py cards` then prints the A, B, C picks.
See `retrieved/review/reviewing_guidelines.md`.

## Adding your own photos

Put a photo in `retrieved/images/<Scientific_name>/` (JPEG, PNG or WebP, at least 1200 px on the long
side), then:

```powershell
python main.py add-photos --species "Boops boops" --credit "Your Name"   # registers new files only
python main.py database                                                  # imports them (pending)
```

Your files are never renamed or overwritten. Photos start as `pending` like any other.

A short extra round of review (for example after collecting more candidates for one species):

```powershell
python main.py scrape --species "Sparus aurata" --pool-size 24          # more candidates (pool-size = total wanted)
python main.py review export --species "Sparus aurata" --only-pending     --out retrieved/review/extra_sheet.xlsx --book retrieved/review/extra_book.pdf
```

## Rules sheets (English, Italian, French)

```powershell
python main.py rules              # the three sheets in fish_game/
python main.py rules --lang fr    # one language
```

The text is in `src/helpers/rules_text.py` and matches the printed cards (name cards without habitat,
QR code on the photo-card backs, 4 double-sided environment cards, 124 cards). Update all three
languages together. The previous English and Italian PDFs are in `legacy/rules_before_update/`.
