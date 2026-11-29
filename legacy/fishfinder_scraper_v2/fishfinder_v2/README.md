# Fishfinder scraper v0.2 — Wikimedia Commons + iNaturalist

This version keeps the existing Wikimedia Commons collector and adds an
independent `sources/inaturalist.py` adapter. Both sources append to the same
manifest and species image folders.

## Install and run

From this folder (the Fishfinder project root):

```powershell
python -m pip install -e .
# Replace CONTACT_EMAIL in scrape_fish_photos.py with a monitored address.
python scrape_fish_photos_v2.py
python create_database.py
```

The first command collects Commons candidates, then the iNaturalist adapter
collects up to three candidates per species/query. Existing files are retained;
manifest paths are used to avoid re-downloading known records. The database
importer now reads `source_name` from the manifest, so iNaturalist images are
not mislabeled as Commons.

## iNaturalist licence policy

Because the physical game is intended to be strictly non-commercial, the
adapter accepts photo-level licences: CC0, CC BY, CC BY-SA, CC BY-NC and
CC BY-NC-SA. It excludes all-rights-reserved and NoDerivatives licences.
Every image still requires attribution where applicable and must be checked
against its exact licence before approval. CC BY-SA and CC BY-NC-SA have
ShareAlike conditions; CC BY-NC-SA additionally restricts commercial use.

The observation's licence is NOT used as a substitute for the photo's licence.
The adapter stores the photo attribution, observation URL, original photo URL,
licence name, and licence URL. It marks all images `pending` for human review.

## Variant caution

For male/female/adult/juvenile search terms, the adapter requires the variant
word (or a small multilingual equivalent) to appear in the observation
metadata/description. This is only a weak text clue, not scientific proof.
If no matching text exists, the photo is not labelled as that variant. Verify
sex and life stage visually before using the teaching comparison cards.

## API etiquette and limitations

- Uses the supported iNaturalist v1 API, not HTML scraping.
- Waits at least about one second between requests and requests modest result
  pages. iNaturalist asks API clients to stay around one request/second and
  recommends bulk exports for large datasets.
- The API returns photo renditions; the adapter requests the `original` size
  where the standard iNaturalist URL pattern allows it.
- It does not claim that a photo is scientifically correct or that its licence
  metadata is legally conclusive. Review image, identity, author, licence,
  and credit before printing.
- If you intend to commercialize the game later, reassess all CC-NC images and
  obtain separate permission or replace them with commercially compatible
  assets.

## Output

- `retrieved/images/<Scientific_name>/`
- `retrieved/metadata/image_manifest.csv`
- `retrieved/metadata/image_manifest.json`
- `db/fishfinder.sqlite3`

New manifest fields include `source_name`, `source_id`, and `observation_id`.
The SQLite importer stores the correct `source_name`; the schema does not yet
persist the external photo/observation IDs as separate columns, but the IDs
remain in the manifest.
