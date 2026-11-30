# AGENTS.md — Fishfinder

Project instructions for coding agents working in this repository.

## Project purpose

Fishfinder is a local Python project for collecting, cataloguing, and reviewing photographs of Mediterranean shallow-water fish. The material supports an educational card game with 30 species, Italian/English/French common names, one photo card and one matching name card per species, four habitat categories, and eight habitat cards.

Teaching comparisons (listed below) must remain variants of the same species:
- *Chromis chromis*: adult and juvenile.
- *Coris julis*: male and female.
- *Thalassoma pavo*: male and female (added later; same rules).

The card backs use a cyan-blue design with a large white snorkelling mask/snorkel logo. Keep this direction consistent if card-generation features are added.

## Expected project layout

```text
fishfinder/
├── AGENTS.md
├── pyproject.toml
├── README.md
├── main.py                  # orchestrator (the only script in the root)
├── report.md                # latest collection report
├── Mediterranean_Fish_Game_Master_Database.xlsx   # species/habitat source of truth
├── src/
│   ├── scrape_fish_photos.py    # scraper CLI and collection logic
│   ├── create_database.py       # SQLite schema, migrations, import
│   ├── fishfinder_species.py    # reads the master spreadsheet
│   ├── add_local_photos.py      # registers photos the owner added by hand (never renames files)
│   ├── make_rules.py            # rules sheets (EN, IT, FR) PDF; text in helpers/rules_text.py
│   ├── review_sheet.py          # review workbook export / import of decisions
│   ├── make_cheatsheets.py      # species cheat sheets PDF; text in helpers/cheatsheet_text.py
│   ├── make_cards.py            # printable card PDFs (photo cards with QR backs, name cards)
│   └── helpers/                 # config, text, licensing, candidates, commons_api,
│                                # inaturalist, images, manifest, progress,
│                                # card_data, card_layout, card_render
├── tests/
├── fish_game/               # rules PDFs, card-back template, print layout; print/ holds the generated, tracked card PDFs
├── legacy/                  # superseded code, kept for reference only
│   └── fishfinder_scraper_v2/
├── db/
│   ├── fishfinder.sqlite3
│   └── backups/             # automatic pre-migration backups
└── retrieved/
    ├── images/
    │   └── <scientific_name>/
    └── metadata/
        ├── image_manifest.csv
        └── image_manifest.json
```

Responsibilities:
- `main.py` is a thin orchestrator (`scrape`, `database`, `all`); keep logic out of it.
- `src/scrape_fish_photos.py` discovers and downloads candidate image files; source-specific
  API code lives in `src/helpers/` (`commons_api.py`, `inaturalist.py`).
- `legacy/` is archived and excluded from lint. Do not import from it, edit it or revive it;
  port ideas into `src/` instead.
- `retrieved/images/` stores image bytes. Do not store image binaries in SQLite.
- `retrieved/metadata/` stores scraper manifests.
- `src/create_database.py` creates/updates SQLite and imports the CSV manifest.
- `db/fishfinder.sqlite3` is generated local data, not source code.

Resolve paths relative to the project root (`src/helpers/config.py` and the scripts in `src/` use `Path(__file__).resolve().parents[...]`), not the current working directory.

## Environment and dependencies

- Python 3.10 or newer.
- Declare runtime and development dependencies in `pyproject.toml`.
- Use the standard-library `sqlite3` module unless a third-party database dependency is justified.
- Use `requests` for HTTP unless the project explicitly adopts another client.
- Install from the project root:

  ```powershell
  python -m pip install -e .
  ```

- Run the workflows from the project root:

  ```powershell
  python main.py scrape [--dry-run] [--species NAME ...] [--sources commons inaturalist]
  python main.py database
  python main.py all          # scrape, then import into SQLite
  ```

- Long-running commands must show a progress bar and finish with a plain-text result report
  (what was downloaded or imported, shortfalls, flags). Keep that behaviour when changing workflows.
- Run `python -m pytest` and `ruff check .` before declaring a change done.

Update `pyproject.toml` whenever dependencies change. Do not rely on undocumented manual package installation.

## Data and database conventions

- Scientific names are stable species identifiers. Preserve correct capitalization and spelling.
- Store Italian, English, and French common names in separate columns.
- Keep species, images, licences, habitats, and image-review decisions as separate relational concepts.
- Enable `PRAGMA foreign_keys = ON` on every SQLite connection.
- Use parameterized SQL for all values; never interpolate scraped or user-provided values into SQL.
- Make database creation and imports repeatable (idempotent), using appropriate `ON CONFLICT` handling.
- Use transactions. Roll back on failure and commit only after a coherent import succeeds.
- Prefer project-relative image paths. Detect missing files and report them clearly.
- Do not silently discard unknown species in a manifest; report them.
- New images must start with review status `pending`. Only mark images `approved` after human review of identity and picture quality (licences are not part of the review: owner decision, see "Image review").
- Make schema changes explicit. Add schema versioning or migrations for non-trivial changes.

## Image collection and source policy

Prefer documented APIs over scraping rendered HTML. Sources, in order of use:
1. **Wikimedia Commons** (MediaWiki API), the primary source.
2. **iNaturalist** (public v1 API), asked only when Commons cannot fill a species' or variant's target.
   Only `quality_grade=research`, non-captive observations are used. The licence of each *photo* is used,
   never the observation's. Male/female and adult/juvenile variants use iNaturalist's sex and life-stage
   annotations (still confirm visually). Keep to about one request per second.

- Use a descriptive HTTP `User-Agent` identifying the project and providing a real contact address.
- Respect API terms, rate limits, and access policies. Use modest request rates, timeouts, and retries with backoff for transient failures.
- Do not bypass authentication, access controls, paywalls, hotlink protections, or technical restrictions.
- Search-result titles are not proof of correct species identification. Collect candidates for human review.
- Preserve source-page URL, original media URL, photographer/creator, credit text, licence name, and licence URL whenever available.
- A missing or ambiguous licence is not permission for distribution. For personal-use printing the owner has waived the licence check during image review (see "Image review"); keep recording the licence and credit.
- Check attribution, ShareAlike, modification, and commercial-use conditions. Printed distribution may have different implications from private study.
- Do not remove watermarks or attribution metadata, or present third-party photographs as original project artwork.
- Prefer sharp underwater photographs showing the whole fish and useful identifying features. Record dimensions and reject files too small for print.
- Validate content type and file size. Sanitize filenames; never trust remote filenames as filesystem paths.
- Do not silently overwrite existing files. Use deterministic names and report collisions.

Useful sources:
- Wikimedia Commons: https://commons.wikimedia.org/
- Wikimedia API image information: https://www.mediawiki.org/wiki/API:Imageinfo
- iNaturalist: https://www.inaturalist.org/
- GBIF: https://www.gbif.org/
- FishBase (primarily for species reference): https://www.fishbase.se/

For sources other than Wikimedia Commons, implement source-specific API access and licence handling in its own module under `src/helpers/`. Do not assume providers share metadata fields or reuse conditions.

### Licence policy

- Always accepted (preliminary check, not legal advice): CC0, public domain, CC BY, CC BY-SA.
- **CC BY-NC and CC BY-NC-SA** are accepted (currently only collected from iNaturalist). The game is designed for personal use only, so non-commercial licences are fine. `--no-noncommercial` excludes them.
- NoDerivatives, all-rights-reserved and unknown licences are rejected.
- iNaturalist does not report the licence version: such images carry `licence-version-unspecified`. The review does not check it (owner decision), but the data is kept.
- New images always stay `pending` until a human picks them in the review.

### Manifest and database fields

Each manifest row records `source_name`, `source_page`, `original_image_url`, `source_id` / `observation_id` (non-Commons sources), licence name/family/URL, `variant`, `variant_basis`, `identification_basis` and `flags`. Commons ids go in `pageid`. SQLite schema is versioned through `MIGRATIONS` (currently v2); every schema change needs a new migration and an automatic backup.

## Species and habitat requirements

- Adult and juvenile *Chromis chromis* remain linked to one species record; record the image variant as `adult` or `juvenile`.
- Male and female *Coris julis* and *Thalassoma pavo* remain linked to one species record; record the image variant as `male` or `female`.
- Do not create duplicate species records for sex or life-stage variants.
- Habitat associations may be non-exclusive. Distinguish primary and secondary associations when curated.
- Do not infer a species' habitat association solely from the background of one photograph.

## Code quality

- Keep scraping, database management, and future card rendering as separate responsibilities.
- Prefer small functions with clear inputs and outputs.
- Add type hints to public functions and non-trivial helpers.
- Handle network, filesystem, CSV, and SQLite errors explicitly. Avoid broad exception handlers that hide causes.
- Use UTF-8 for text and `utf-8-sig` when reading CSVs that may have been saved by spreadsheet software.
- Logs should identify the species/query/file and distinguish skipped, failed, and successful operations.
- Never log credentials, private tokens, or personal data.
- When tests are introduced, cover metadata parsing, licence filtering, filename sanitization, manifest import, and idempotent database setup.
- Keep formatting and lint configuration in `pyproject.toml`.

## Image review

- Candidate ranking penalises portrait photos (cards are landscape and centre-cropped). Photos added by hand are registered with `python main.py add-photos` as source `User-provided`, status `pending`.

- Review decisions live in `image_reviews` (`pending` / `approved` / `rejected`, with `reviewed_at`). Only a human decision changes a status; code must never approve images.
- `python main.py review export` writes `retrieved/review/review_book.pdf` (one page per species, all candidates side by side) and `image_review_sheet.xlsx` (shared via Google Sheets). Reviewers fill one drop-down, `pick`: `A-profile` / `B-habitat` / `C-detail` (approve with that card slot), `spare` (approve, no slot), `reject`, `unsure` (ignored). `python main.py review import` applies it: `photo_slot` is unique per species, conflicts are reported not forced, the database is backed up first, and re-importing is safe. The export refuses to overwrite a sheet that may hold reviewers' work.
- **Owner decision:** the review checks identity, variant and picture quality only. Reviewers do **not** check licences (the game is for personal use only). Licence, credit and source data stay in the database, and the card fronts still print the photographer credit. Do not use these photos beyond personal use without checking their licences first.
- Scraped text written into the workbook is stored as plain text (never as formulas).
- `retrieved/review/reviewing_guidelines.md` is the reviewers' guide; keep it in step with the sheet columns and the book.

## Rules sheets

- The rules in English, Italian and French are generated by `python main.py rules` from `src/helpers/rules_text.py` into `fish_game/` (the PDFs are outputs: edit the text module, never the PDFs). The three languages have the same sections and must describe the cards exactly as printed: 30 name cards (no habitat), 90 photo cards with a QR code on the back, 4 double-sided environment cards (illustration; hidden species list on the back), 124 cards in total. Change all three languages together whenever the cards or rules change. The originals are kept in `legacy/rules_before_update/`.

## Card generation

- `python main.py cards` builds `fish_game/print/*.pdf`. Keep card rendering (`card_render.py`), geometry (`card_layout.py`) and content/selection (`card_data.py`) separate from scraping and database code; cards only *read* the database.
- `photo_cards.pdf` also holds the 4 environment cards after the photo cards (front: vector illustration from `card_art.py` with the habitat points H; back: the hidden list of associated species, from the database). Rules: H = Rocky shores 1, Sandy bottoms 2, Open water 2, Posidonia 3; secondary habitat +1. The spreadsheet inventory says the species list is the back of the same habitat card, while the rules PDFs say 4 separate list cards; the double-sided version is built (`--no-habitat-cards` omits them).
- **Name cards never show the habitat.** Players must guess the species AND the environment as two separate guesses, so the habitat lives only on the hidden backs of the environment cards and in the photo-card QR code. Name card layout (per the spreadsheet card spec): latin name large, then English, Francais, Italiano. Do not add habitat text to name cards, and do not offer a "beginner" name deck.
- Odd PDF pages are fronts, even pages are backs with columns mirrored for long-edge duplex. Never change one without the other.
- Photo-card backs carry a QR code with the same facts as the matching name card (scientific name, IT/EN/FR names, habitats). Natural-language answers must never be printed on a photo-card back. Keep the QR payload short so it stays scannable.
- Card backs follow `fish_game/images/Mediterranean Snorkel Card.png` (cyan with white mask/snorkel logo). The layout constants are measured from `fish_game/images/printout.jpg`.
- Only `approved` images are printed by default, in the reviewer's slot order A, B, C. `--include-pending` is a draft mode and must mark cards as DRAFT. Keep photographer credit and licence on photo fronts.

## Cheat sheets

- `python main.py cheatsheets` builds `fish_game/print/cheat_sheets.pdf` (A4 landscape, 6 species per page, then a photo-credits page), modelled on `Mediterranean Fish Identification Guide example.png`. Pictures are the reviewed real photographs (slot A; one per variant for *Chromis chromis*, *Coris julis* and *Thalassoma pavo*), never generated art. Habitats come from the database; distinctive signs, depth and size are hand-written in `src/helpers/cheatsheet_text.py` (one entry per species; a test enforces all 30). It is a study aid: it shows habitats, so it must not be used during play.

## Spreadsheet curation

The master spreadsheet is the source of truth for species and habitats. The importer uses its `Specie` sheet; known unresolved problems (e.g. *Gobius auratus* primary habitat, differences against the `Habitat` sheet) are listed in `report.md`. Report such data problems; do not silently guess fixes.

## Generated and local files

- Treat `retrieved/images/`, `db/fishfinder.sqlite3` and `db/backups/` as generated/local data (git-ignored). `fish_game/print/` (the printable card PDFs) is generated but **tracked**: the owner wants it backed up. The PDFs are about 23 MB, so commit a new version only when the cards really changed, never as a side effect of unrelated work. `retrieved/metadata/` and `retrieved/review/` (manifests, review book and sheet, reviewing guidelines) are not ignored; `retrieved/review/reviewing_guidelines.md` is hand-written and must not be overwritten by code. `legacy/` is archived reference code and must not be modified.
- Do not commit large image collections or the local database unless explicitly requested. `retrieved/review/review_book.pdf` is about 25 MB and regenerated on demand; avoid committing it repeatedly.
- If using version control, ignore generated data and local environment files in `.gitignore`.
- Do not delete, replace, or bulk-reprocess collected images without explicit instruction.
- Back up SQLite before destructive migrations or bulk updates.

## Definition of done

A change is complete when:
1. It respects the separation of concerns above.
2. Paths work on Windows and are resolved relative to the project root.
3. Dependencies are declared in `pyproject.toml`.
4. Database writes are parameterized, transactional, and repeatable.
5. Image source and licence metadata are preserved.
6. Unverified images remain pending review.
7. Relevant tests or reproducible manual verification are provided.
8. User-facing instructions explain how to run the changed workflow.
