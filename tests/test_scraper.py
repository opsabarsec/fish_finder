from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from src import scrape_fish_photos as scraper
from src.fishfinder_species import SpeciesRecord
from src.helpers import candidates as h_candidates
from src.helpers import commons_api as h_api
from src.helpers import images as h_images
from src.helpers import inaturalist as h_inat
from src.helpers import licensing as h_licensing
from src.helpers import manifest as h_manifest
from src.helpers import text as h_text


def make_page(**overrides):
    metadata = {
        "LicenseShortName": {"value": "CC BY-SA 4.0"},
        "LicenseUrl": {"value": "https://creativecommons.org/licenses/by-sa/4.0"},
        "Artist": {"value": '<a href="//x">Jane <b>Diver</b></a>'},
        "Credit": {"value": "Own work"},
        "ImageDescription": {"value": "A fish &amp; reef"},
        "Categories": {"value": "Sparus aurata|Underwater photographs"},
    }
    metadata.update(overrides.pop("metadata", {}))
    info = {
        "url": "https://upload.wikimedia.org/x/Fish.jpg",
        "thumburl": "https://upload.wikimedia.org/thumb/Fish.jpg",
        "width": 3000,
        "height": 2000,
        "mime": "image/jpeg",
        "size": 1_000_000,
        "extmetadata": metadata,
    }
    info.update(overrides.pop("info", {}))
    page = {"pageid": 42, "title": "File:Fish.jpg", "imageinfo": [info]}
    page.update(overrides)
    return page


# --- filenames and metadata -------------------------------------------------

@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ('a<b>c:"d"/e\\f|g?h*', "a_b_c__d__e_f_g_h"),
        ("  spaced   name  ", "spaced_name"),
        ("", "unnamed"),
        ("...", "unnamed"),
        ("CON", "_CON"),
        ("nul.txt", "_nul.txt"),
    ],
)
def test_safe_filename(raw, expected):
    assert h_text.safe_filename(raw) == expected


def test_safe_filename_truncates_and_is_never_a_path():
    result = h_text.safe_filename("../../etc/passwd" + "x" * 300, max_length=50)
    assert len(result) <= 50
    assert "/" not in result and "\\" not in result


def test_image_filename_is_short_deterministic_and_unique_per_page():
    name = h_images.image_filename("Chromis chromis", "juvenile", 123, "image/jpeg")
    assert name == "chromis_chromis_juvenile_123.jpg"
    assert h_images.image_filename("Sparus aurata", "", 7, "image/png") == "sparus_aurata_any_7.png"
    assert name != h_images.image_filename("Chromis chromis", "juvenile", 124, "image/jpeg")


def test_clean_metadata_strips_html_and_entities():
    assert h_text.clean_metadata('<a href="x">Jane</a><br/>Doe &amp; Co') == "Jane Doe & Co"
    assert h_text.clean_metadata(None) == ""


# --- licence filtering ------------------------------------------------------

@pytest.mark.parametrize(
    ("name", "family"),
    [
        ("CC0", "CC0"),
        ("CC0 1.0", "CC0"),
        ("Public domain", "PD"),
        ("Public Domain Mark", "PD"),
        ("CC BY 2.0", "CC-BY"),
        ("CC BY 4.0", "CC-BY"),
        ("CC BY-SA 2.5", "CC-BY-SA"),
        ("CC BY-SA 3.0 de", "CC-BY-SA"),
        ("CC BY-SA 3.0 IGO", "CC-BY-SA"),
        ("cc by-sa 4.0", "CC-BY-SA"),
    ],
)
def test_classify_license_accepts(name, family):
    assert h_licensing.classify_license(name) == family


@pytest.mark.parametrize(
    "name",
    ["", "CC BY-NC 4.0", "CC BY-ND 2.0", "CC BY-NC-SA 3.0", "GFDL", "Copyrighted free use",
     "All rights reserved", "Fair use"],
)
def test_classify_license_rejects(name):
    assert h_licensing.classify_license(name) is None


def test_parse_candidate_accepts_and_cleans():
    candidate, reason = h_candidates.parse_candidate(make_page())
    assert reason == ""
    assert candidate is not None
    assert candidate.artist == "Jane Diver"
    assert candidate.description == "A fish & reef"
    assert candidate.license_family == "CC-BY-SA"
    assert candidate.pageid == 42


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({"metadata": {"LicenseShortName": {"value": "CC BY-NC 4.0"}}}, "licence not allowed"),
        ({"metadata": {"LicenseShortName": {"value": ""}}}, "licence not allowed: missing"),
        ({"metadata": {"NonFree": {"value": "true"}}}, "non-free"),
        ({"metadata": {"Artist": {"value": ""}}}, "author"),
        ({"metadata": {"Artist": {"value": "Unknown author"}}}, "author"),
        ({"info": {"width": 800, "height": 600}}, "too small"),
        ({"info": {"mime": "image/gif"}}, "unsupported type"),
        ({"info": {"mime": "image/svg+xml"}}, "unsupported type"),
        ({"info": {"url": ""}}, "no file URL"),
        ({"imageinfo": []}, "no imageinfo"),
    ],
)
def test_parse_candidate_rejections(overrides, expected):
    candidate, reason = h_candidates.parse_candidate(make_page(**overrides))
    assert candidate is None
    assert expected in reason


def test_public_domain_without_author_is_allowed():
    page = make_page(metadata={"LicenseShortName": {"value": "Public domain"},
                               "Artist": {"value": ""}})
    candidate, _ = h_candidates.parse_candidate(page)
    assert candidate is not None


def test_text_search_candidates_are_flagged_and_score_lower():
    by_category, _ = h_candidates.parse_candidate(make_page(), "category")
    by_text, _ = h_candidates.parse_candidate(make_page(), "text")
    assert "identity-from-text-search" in by_text.flags
    assert by_text.score < by_category.score


@pytest.mark.parametrize(
    ("title", "description"),
    [
        ("File:Venise, étal de dorades d'un poissonnier.JPG", ""),
        ("File:Dorade al mercato.jpg", ""),
        ("File:Daurade-royale, Surfcasting 2017.jpg", ""),
        ("File:Fish.jpg", "Grilled fish on a plate"),
        ("File:Coris julis N331.jpg", "Plate from the Biodiversity Heritage Library"),
        ("File:Fish.jpg", "A chromolithograph of a wrasse"),
    ],
)
def test_food_and_non_photos_are_rejected(title, description):
    page = make_page(title=title, metadata={"ImageDescription": {"value": description}})
    candidate, reason = h_candidates.parse_candidate(page)
    assert candidate is None
    assert "non-photo/food keyword" in reason


@pytest.mark.parametrize(
    ("title", "description", "flag"),
    [
        ("File:Bream at Sea Life Centre.jpg", "", "captive"),
        ("File:Daurades royales en bassin (Ifremer).jpg", "", "captive"),
        ("File:Fish.jpg", "Gilthead bream from an aquaculture farm", "captive"),
        ("File:Halocynthia papillosa (Linnaeus, 1767), Chromis chromis (Linnaeus, 1758).jpg", "",
         "multi-species-title"),
    ],
)
def test_content_flags(title, description, flag):
    page = make_page(title=title, metadata={"ImageDescription": {"value": description}})
    candidate, _ = h_candidates.parse_candidate(page)
    assert flag in candidate.flags


def test_captive_and_multispecies_rank_below_clean_underwater_photo():
    clean, _ = h_candidates.parse_candidate(make_page(title="File:Sparus aurata.jpg", pageid=1))
    captive, _ = h_candidates.parse_candidate(make_page(title="File:Sparus aurata aquarium.jpg",
                                                   pageid=2))
    assert clean.score > captive.score


@pytest.mark.parametrize(
    ("title", "description", "variant", "conflict"),
    [
        ("File:Coris julis (female).jpg", "", "male", True),
        ("File:Coris julis (mâle).jpg", "", "female", True),
        ("File:Coris julis male.jpg", "", "male", False),
        ("File:Coris julis.jpg", "A male and a female courting", "male", False),
        ("File:Coris julis.jpg", "A male and a female courting", "female", False),
        ("File:Coris julis.jpg", "", "male", False),
        ("File:Coris julis.jpg", "female wrasse", "juvenile", False),
    ],
)
def test_conflicts_with_variant(title, description, variant, conflict):
    page = make_page(title=title, metadata={"ImageDescription": {"value": description}})
    candidate, _ = h_candidates.parse_candidate(page)
    assert h_candidates.conflicts_with_variant(candidate, variant) is conflict


def test_resolution_score_is_capped_so_giant_files_do_not_dominate():
    big, _ = h_candidates.parse_candidate(make_page(info={"width": 8000, "height": 6000}))
    ok, _ = h_candidates.parse_candidate(make_page(info={"width": 3000, "height": 2000}))
    assert big.score == ok.score


def test_order_diverse_spreads_photographers():
    def cand(pageid, artist, score):
        c, _ = h_candidates.parse_candidate(make_page(pageid=pageid,
                                                 metadata={"Artist": {"value": artist}}))
        c.score = score
        return c

    ranked = h_candidates.order_diverse([
        cand(1, "Alice", 10), cand(2, "Alice", 9), cand(3, "Bob", 5), cand(4, "Cara", 4),
    ])
    assert [c.pageid for c in ranked] == [1, 3, 4, 2]


def test_plan_queries_gives_variants_to_teaching_species():
    chromis = SpeciesRecord("Chromis chromis", "", "", "", None, (), "", ("", "", ""), "",
                            ("adult", "juvenile"))
    plain = SpeciesRecord("Sparus aurata", "", "", "", None, (), "", ("", "", ""), "", ())
    plans = scraper.plan_queries(chromis, 8)
    # juvenile first so it claims its files; adult last, with the unqualified fallback
    assert [(v, fallback) for v, _, fallback in plans] == [("juvenile", False), ("adult", True)]
    assert scraper.plan_queries(plain, 8) == [("", 8, False)]
    coris = SpeciesRecord("Coris julis", "", "", "", None, (), "", ("", "", ""), "",
                          ("male", "female"))
    assert not any(fallback for _, _, fallback in scraper.plan_queries(coris, 8))


def test_search_term_uses_category_then_text():
    assert h_api.build_search_term("Chromis chromis", "juvenile", True) == (
        'filetype:bitmap incategory:"Chromis chromis" juvenile'
    )
    assert h_api.build_search_term("Sparus aurata", "", False) == (
        'filetype:bitmap "Sparus aurata"'
    )


# --- contact / CLI ----------------------------------------------------------

def test_resolve_contact(monkeypatch, tmp_path):
    no_env = tmp_path / "missing.env"
    monkeypatch.delenv(scraper.CONTACT_ENV_VAR, raising=False)
    assert scraper.resolve_contact(None, no_env) is None
    assert scraper.resolve_contact("not-an-email", no_env) is None
    assert scraper.resolve_contact("someone@example.com", no_env) is None
    assert scraper.resolve_contact("real@person.org", no_env) == "real@person.org"
    monkeypatch.setenv(scraper.CONTACT_ENV_VAR, "env@person.org")
    assert scraper.resolve_contact(None, no_env) == "env@person.org"


def test_contact_from_dotenv_with_precedence(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# comment\nOTHER=1\nexport FISHFINDER_CONTACT = \"file@person.org\"  \n",
        encoding="utf-8-sig",
    )
    monkeypatch.delenv(scraper.CONTACT_ENV_VAR, raising=False)
    assert scraper.resolve_contact(None, env_file) == "file@person.org"
    monkeypatch.setenv(scraper.CONTACT_ENV_VAR, "env@person.org")
    assert scraper.resolve_contact(None, env_file) == "env@person.org"
    assert scraper.resolve_contact("cli@person.org", env_file) == "cli@person.org"


def test_read_dotenv_handles_empty_and_inline_comments(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("", encoding="utf-8")
    assert scraper.read_dotenv(env_file) == {}
    env_file.write_text("A=x # note\nB='y z'\nbad line\n", encoding="utf-8")
    assert scraper.read_dotenv(env_file) == {"A": "x", "B": "y z"}


def test_main_refuses_without_contact(monkeypatch, tmp_path):
    monkeypatch.delenv(scraper.CONTACT_ENV_VAR, raising=False)
    monkeypatch.setattr(scraper, "ENV_FILE", tmp_path / "nope.env")
    assert scraper.main(["--dry-run"]) == 2


# --- image validation, manifest, orphan recovery ----------------------------

def write_image(path: Path, size=(1400, 900), fmt="JPEG") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, (10, 120, 200)).save(path, fmt)


def test_validate_image_file(tmp_path):
    good = tmp_path / "good.jpg"
    write_image(good)
    assert h_images.validate_image_file(good, "image/jpeg") == (1400, 900, "image/jpeg")

    with pytest.raises(h_images.ImageValidationError):
        h_images.validate_image_file(good, "image/png")  # mime mismatch

    small = tmp_path / "small.jpg"
    write_image(small, (300, 200))
    with pytest.raises(h_images.ImageValidationError):
        h_images.validate_image_file(small, "image/jpeg")

    bogus = tmp_path / "bogus.jpg"
    bogus.write_bytes(b"<html>not an image</html>")
    with pytest.raises(h_images.ImageValidationError):
        h_images.validate_image_file(bogus, "image/jpeg")


def test_manifest_round_trip_is_atomic_and_utf8(tmp_path):
    csv_path = tmp_path / "meta" / "m.csv"
    json_path = tmp_path / "meta" / "m.json"
    records = {
        "retrieved/images/a.jpg": {
            "scientific_name": "Sparus aurata", "local_path": "retrieved/images/a.jpg",
            "file_name": "a.jpg", "photographer": "José Ñandú", "review_status": "pending",
        }
    }
    h_manifest.write_manifests(records, csv_path, json_path)
    loaded = h_manifest.load_manifest(csv_path)
    assert loaded["retrieved/images/a.jpg"]["photographer"] == "José Ñandú"
    assert loaded["retrieved/images/a.jpg"]["review_status"] == "pending"
    assert not list(csv_path.parent.glob("*.tmp"))
    assert json_path.exists()


def test_orphan_file_is_adopted_not_overwritten(tmp_path, monkeypatch):
    monkeypatch.setattr(scraper, "BASE_DIR", tmp_path)
    monkeypatch.setattr(scraper, "IMAGE_DIR", tmp_path / "retrieved" / "images")
    species = SpeciesRecord("Sparus aurata", "Orata", "Gilthead seabream", "Daurade royale",
                            "posidonia", (), "", ("", "", ""), "", ())
    candidate, _ = h_candidates.parse_candidate(make_page())

    destination = (tmp_path / "retrieved" / "images" / "Sparus_aurata"
                   / h_images.image_filename("Sparus aurata", "", 42, "image/jpeg"))
    write_image(destination)
    before = destination.read_bytes()

    records: dict[str, dict[str, str]] = {}
    hashes: set[str] = set()
    # session=None proves no network access happens for an existing file
    assert scraper.collect_candidate(None, species, candidate, "", records, hashes, 0) is True

    (record,) = records.values()
    assert record["review_status"] == "pending"
    assert record["local_path"] == "retrieved/images/Sparus_aurata/sparus_aurata_any_42.jpg"
    assert "recovered-existing-file" in record["flags"]
    assert record["licence_family"] == "CC-BY-SA"
    assert record["sha256"] in hashes
    assert destination.read_bytes() == before


def test_invalid_existing_file_is_reported_not_overwritten(tmp_path, monkeypatch):
    monkeypatch.setattr(scraper, "BASE_DIR", tmp_path)
    monkeypatch.setattr(scraper, "IMAGE_DIR", tmp_path / "retrieved" / "images")
    species = SpeciesRecord("Sparus aurata", "", "", "", None, (), "", ("", "", ""), "", ())
    candidate, _ = h_candidates.parse_candidate(make_page())
    destination = (tmp_path / "retrieved" / "images" / "Sparus_aurata"
                   / h_images.image_filename("Sparus aurata", "", 42, "image/jpeg"))
    destination.parent.mkdir(parents=True)
    destination.write_bytes(b"corrupt")

    records: dict[str, dict[str, str]] = {}
    assert scraper.collect_candidate(None, species, candidate, "", records, set(), 0) is False
    assert records == {}
    assert destination.read_bytes() == b"corrupt"


def test_text_search_rejects_files_not_naming_species():
    page = make_page(title="File:Juvenile smooth trunkfish Lactophrys triqueter.jpg")
    candidate, reason = h_candidates.parse_candidate(page, "text", "Chromis chromis")
    assert candidate is None and reason == "species not named in title"


def test_category_hit_without_species_name_is_flagged_and_penalised():
    page = make_page(title="File:Costa Cabo de Gata 27.JPG")
    plain, _ = h_candidates.parse_candidate(page, "category")
    flagged, _ = h_candidates.parse_candidate(page, "category", "Chromis chromis")
    assert "species-not-in-text" in flagged.flags
    assert flagged.score == round(plain.score - 5.0, 2)


# --- iNaturalist ------------------------------------------------------------

def make_observation(**photo_overrides):
    photo = {
        "id": 99,
        "license_code": "cc-by-nc",
        "original_dimensions": {"width": 2048, "height": 1536},
        "url": "https://inaturalist-open-data.s3.amazonaws.com/photos/99/square.jpg",
        "attribution": "(c) Jane Doe, some rights reserved (CC BY-NC)",
        "flags": [],
        "hidden": False,
        **photo_overrides,
    }
    return {"id": 5, "uri": "https://www.inaturalist.org/observations/5", "photos": [photo]}


def test_inat_candidate_fields_and_flags():
    candidate, _ = h_inat.parse_observation(make_observation(), "female", ["cc-by-nc"])
    assert candidate.source_name == "iNaturalist"
    assert candidate.url.endswith("/original.jpg")
    assert candidate.license_family == "CC-BY-NC"
    assert candidate.variant_basis == "inaturalist-annotation"
    assert "inaturalist-research-grade" in candidate.flags
    assert candidate.source_id == "99" and candidate.observation_id == "5"


@pytest.mark.parametrize(
    "overrides,codes,reason",
    [
        ({"license_code": None}, ["cc-by-nc"], "photo licence not allowed"),
        ({"license_code": "cc-by-nd"}, ["cc-by-nc"], "photo licence not allowed"),
        ({}, ["cc-by"], "non-commercial licence excluded"),
        ({"original_dimensions": {"width": 300, "height": 200}}, ["cc-by-nc"], "too small"),
        ({"attribution": ""}, ["cc-by-nc"], "no attribution text"),
        ({"hidden": True}, ["cc-by-nc"], "photo hidden or flagged"),
    ],
)
def test_inat_rejections(overrides, codes, reason):
    candidate, got = h_inat.parse_observation(make_observation(**overrides), "", codes)
    assert candidate is None and got == reason


def test_inat_licence_codes_respect_noncommercial_switch():
    assert "cc-by-nc" in h_inat.allowed_licence_codes(True)
    assert not {"cc-by-nc", "cc-by-nc-sa"} & set(h_inat.allowed_licence_codes(False))


def test_inat_filename_never_clashes_with_commons():
    inat = h_images.image_filename("Coris julis", "female", 99, "image/jpeg", "inat")
    commons = h_images.image_filename("Coris julis", "female", 99, "image/jpeg")
    assert inat == "coris_julis_female_inat-99.jpg" and inat != commons


def test_record_flags_are_not_duplicated():
    species = SpeciesRecord("Sparus aurata", "Orata", "Gilthead seabream", "Daurade royale",
                            "posidonia", (), "", ("", "", ""), "", ())
    candidate, _ = h_candidates.parse_candidate(make_page())
    candidate.flags = ["captive", "variant-assumed"]
    info = h_images.ImageInfo("abc", 1, 1400, 900, "image/jpeg")
    record = scraper.make_record(
        species, candidate, "", "q", scraper.IMAGE_DIR / "x.jpg", info, "original",
        ["captive", "extra"],
    )
    assert record["flags"] == "captive;variant-assumed;extra"
