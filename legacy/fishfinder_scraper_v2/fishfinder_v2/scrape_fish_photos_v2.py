"""Fishfinder two-source collector: Wikimedia Commons + iNaturalist.

Run from this directory after installing the project's dependencies:
    python scrape_fish_photos_v2.py

The existing Commons workflow is retained. iNaturalist candidates are appended
into the same image folders and CSV/JSON manifest, with source provenance.
"""
from __future__ import annotations

import logging
import time

import requests

import scrape_fish_photos as commons
from sources.inaturalist import collect_species as collect_inaturalist_species

LOGGER = logging.getLogger("fishfinder.scraper.v2")


def main() -> int:
    if commons.CONTACT_EMAIL == "replace-with-your-email@example.com":
        LOGGER.warning("Replace CONTACT_EMAIL in scrape_fish_photos.py before running.")

    commons.IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    commons.METADATA_DIR.mkdir(parents=True, exist_ok=True)
    records = commons.load_existing_manifest()
    total_commons = 0
    total_inat = 0

    LOGGER.info("Existing manifest records: %d", len(records))
    # Pass 1: the original Wikimedia Commons source.
    for scientific_name, common_name, queries in commons.SPECIES:
        try:
            total_commons += commons.collect_species(
                scientific_name, common_name, queries, records
            )
        except KeyboardInterrupt:
            LOGGER.warning("Interrupted during Commons pass; saving progress.")
            commons.write_manifests(records)
            return 130

    # Pass 2: iNaturalist. A separate session/User-Agent identifies this client.
    session = requests.Session()
    session.headers.update({
        "User-Agent": commons.USER_AGENT + " / iNaturalist adapter",
        "Accept": "application/json",
    })
    try:
        for scientific_name, common_name, queries in commons.SPECIES:
            try:
                count = collect_inaturalist_species(
                    session=session,
                    scientific_name=scientific_name,
                    common_name=common_name,
                    queries=queries,
                    image_root=commons.IMAGE_DIR,
                    base_dir=commons.BASE_DIR,
                    existing_records=records,
                    max_images_per_query=3,
                    min_width=commons.MIN_IMAGE_WIDTH,
                    max_image_size_mb=commons.MAX_IMAGE_SIZE_MB,
                )
                total_inat += count
            except (requests.RequestException, ValueError, KeyError) as error:
                LOGGER.exception("iNaturalist failed for %s: %s", scientific_name, error)
            time.sleep(1.1)
    except KeyboardInterrupt:
        LOGGER.warning("Interrupted during iNaturalist pass; saving progress.")
    finally:
        session.close()
        commons.write_manifests(records)

    LOGGER.info("Finished. New Commons images: %d", total_commons)
    LOGGER.info("New iNaturalist images: %d", total_inat)
    LOGGER.info("Total manifest records: %d", len(records))
    LOGGER.info("All newly collected images remain pending human review.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
