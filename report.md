# Fishfinder – first full collection run

Run: `python main.py all` (scrape from Wikimedia Commons, then import into SQLite).
Status: **complete, no errors.** All 227 images are still **pending human review**.

## 1. At a glance

| Item | Result |
|---|---|
| Species in database | 30 |
| Images downloaded | 227 of 244 targeted (93 %) |
| Disk space used | 829.8 MB |
| Images imported into SQLite | 227 new, 0 updated, 0 skipped, 0 failed |
| Missing files / unknown species in manifest | 0 / 0 |
| Review status | 227 pending, 0 approved |
| Habitats / species–habitat associations | 4 / 70 |

Locations:
- Images: `retrieved/images/<Scientific_name>/`
- Manifest: `retrieved/metadata/image_manifest.csv` (and `.json`)
- Database: `db/fishfinder.sqlite3` (schema v1)

## 2. Collection results

Targets: 8 images per species; 5 per variant for the two teaching comparisons.
"Found" is the number of candidates that passed the automatic filters (size, licence, author, content keywords).

### Species that reached their target (25 of 30)

Every species not listed in the next table collected its full target. The largest candidate pools
were *Sarpa salpa* (116), *Epinephelus marginatus* (96), *Sparus aurata* (73) and *Mugil cephalus* (70),
so there is room to be strict at review time. The tightest pool that still met its target was
*Symphodus mediterraneus* (8 found, 8 saved), which has no spare candidates if one is rejected.

### Shortfalls (5 queries, 17 images missing)

| Species [variant] | Saved / target | Found | Why it matters |
|---|---|---|---|
| *Coris julis* [female] | 0 / 5 | 0 | **No female photo.** The male/female teaching pair cannot be completed from this run. |
| *Gobius auratus* | 1 / 8 | 1 | Almost no usable free photos on Commons. |
| *Tripterygion tripteronotum* | 5 / 8 | 5 | Few candidates. |
| *Diplodus annularis* | 7 / 8 | 7 | One short. |
| *Chromis chromis* [juvenile] | 4 / 5 | 4 | One short. |

Reasons candidates were rejected include: too small for print, unsupported file type, non-photo or food
keywords, missing author, and species not named in the title (text-search hits only).

### Teaching comparisons

- ***Chromis chromis***: 4 juvenile + 5 adult. The adult images come from the species' general category
  because Commons files rarely say "adult". They are flagged `variant-assumed`
  (**5 images**) and the reviewer must confirm they show adults.
- ***Coris julis***: 5 male, **0 female**. The female search returned nothing usable (the male query already
  skips files that say "female").

## 3. Licences

| Licence family | Images | Share |
|---|---|---|
| CC BY-SA | 133 | 59 % |
| CC BY | 83 | 37 % |
| CC0 | 6 | 3 % |
| Public domain | 5 | 2 % |

This is a preliminary metadata check, not a legal determination. Attribution is required for 216 images
(CC BY and CC BY-SA), and ShareAlike applies to 133. Check the conditions against how the cards will be printed
and distributed before approving anything. Author and credit text are stored in the manifest and database.

## 4. Items needing human attention

### 4.1 Image review (all 227)
Identity, image quality and licence must be checked by a person; nothing is approved.
Prioritise:
- **13 images** flagged `species-not-in-text`: the title and description do not name the species, so identity
  is least certain. Filter the `flags` column of the CSV for them.
- **5 images** flagged `variant-assumed` (*Chromis chromis* adult).
- Any flagged `captive` or `multi-species-title`, if present (see the `flags` column).

### 4.2 Spreadsheet data problems
**Gobius auratus** – the "Habitat primario" cell contains `Ghiozzo dorato` (a common name), not one of the four
habitats, so no primary habitat was stored. Fix the cell in `Mediterranean_Fish_Game_Master_Database.xlsx`.

### 4.3 Habitat sheets disagree (14 species)
The database uses the **`Specie`** sheet. The separate **`Habitat`** sheet differs for 14 species:

- In 13 species the `Specie` sheet lists **extra** habitats, mostly `posidonia`, `rocks` or `sandy_bottoms`:
  *Sparus aurata, Oblada melanura, Chromis chromis, Coris julis, Diplodus annularis, Mullus surmuletus,
  Serranus cabrilla, Serranus scriba, Symphodus tinca, Atherina boyeri, Gobius auratus, Scorpaena porcus,
  Dentex dentex*.
- ***Dicentrarchus labrax*** is a true conflict: `Specie` = rocks + sandy_bottoms, `Habitat` = open_water +
  sandy_bottoms.

Decide which sheet is authoritative, and whether the extra habitats are secondary associations.
Habitats should not be inferred from a single photo's background.

## 5. Suggested next steps

1. Decide how to fill the gaps: *Coris julis* female (no candidates), then *Gobius auratus*,
   *Tripterygion tripteronotum*, *Diplodus annularis* and juvenile *Chromis chromis*. Options are another
   source such as iNaturalist (with its own licence handling), a wider Commons query, or your own photographs.
2. Review images, starting with the flagged ones, and set the status per image.
3. Correct the spreadsheet (Gobius habitat, habitat-sheet conflicts), then re-run `python main.py database`.
   The import is repeatable and does not overwrite review decisions.
4. Re-running `python main.py scrape` only adds missing images and never overwrites existing files.

## 6. Update: gap-filling run with iNaturalist

Added an iNaturalist source (`src/helpers/inaturalist.py`). It is queried only when Commons cannot fill
a variant's target. Results: **17 new images, all targets now met (244 / 244)**.

| Species [variant] | Now | Source of the new images |
|---|---|---|
| *Coris julis* [female] | 5 / 5 | iNaturalist, sex annotation = female |
| *Gobius auratus* | 8 / 8 | iNaturalist (7 added) |
| *Tripterygion tripteronotum* | 8 / 8 | iNaturalist (3 added) |
| *Diplodus annularis* | 8 / 8 | iNaturalist (1 added) |
| *Chromis chromis* [juvenile] | 5 / 5 | iNaturalist, life stage = juvenile (1 added) |

Database: schema v2 (adds `source_id`, `observation_id`; the old database was backed up to `db/backups/`),
244 images (227 Commons + 17 iNaturalist), all pending review.

**Licences:** all 17 new images are **CC BY-NC (16) or CC BY-NC-SA (1)**, accepted because the game is
for personal use only. The iNaturalist API does not give the licence version, so check each photo page before approving
(`licence-version-unspecified` flag). Use `--no-noncommercial` to exclude NC photos.

Variant and identity: iNaturalist photos are community-verified (research grade) and the male/female and
adult/juvenile variants use iNaturalist's own annotations, which are stronger than keyword guessing but
still need a visual check.

The spreadsheet issues in section 4.2 and 4.3 are unchanged: they need your decision.
