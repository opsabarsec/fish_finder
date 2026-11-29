from __future__ import annotations

import pytest
from PIL import Image

from src import add_local_photos as alp


@pytest.fixture()
def project(tmp_path, monkeypatch):
    images = tmp_path / "retrieved" / "images"
    (images / "Boops_boops").mkdir(parents=True)
    store: dict[str, dict[str, str]] = {}
    monkeypatch.setattr(alp, "BASE_DIR", tmp_path)
    monkeypatch.setattr(alp, "load_manifest", lambda: dict(store))
    monkeypatch.setattr(alp, "write_manifests", lambda records: store.update(records))
    return images, store


def photo(path, size=(1600, 1067), fmt="JPEG", colour=(10, 100, 160)):
    Image.new("RGB", size, colour).save(path, fmt)


def test_adds_new_photos_without_touching_files(project):
    images, store = project
    jpeg = images / "Boops_boops" / "mine1.jpeg"
    no_extension = images / "Boops_boops" / "mine_2"
    photo(jpeg)
    photo(no_extension, fmt="WEBP", colour=(200, 50, 50))
    before = {p.name: p.read_bytes() for p in (jpeg, no_extension)}

    added, problems = alp.adopt({"boops boops"}, "Me", "", images)
    assert len(added) == 2 and not problems
    rows = list(store.values())
    assert {row["source_name"] for row in rows} == {"User-provided"}
    assert {row["mime"] for row in rows} == {"image/jpeg", "image/webp"}
    assert all(row["review_status"] == "pending" and row["photographer"] == "Me" for row in rows)
    assert {p.name: p.read_bytes() for p in (jpeg, no_extension)} == before  # untouched


def test_second_run_adds_nothing_and_duplicates_are_reported(project):
    images, _ = project
    photo(images / "Boops_boops" / "a.jpg")
    assert len(alp.adopt(None, "", "", images)[0]) == 1
    assert alp.adopt(None, "", "", images) == ([], [])
    photo(images / "Boops_boops" / "copy.jpg")  # same pixels as a.jpg
    added, problems = alp.adopt(None, "", "", images)
    assert added == [] and any("identical" in p for p in problems)


def test_bad_files_and_unknown_folders_are_reported_not_fatal(project):
    images, store = project
    (images / "Boops_boops" / "notes.jpg").write_text("not an image")
    photo(images / "Boops_boops" / "tiny.jpg", size=(300, 200))
    (images / "Mystery_fish").mkdir()
    added, problems = alp.adopt(None, "", "", images)
    assert added == [] and not store
    assert len(problems) == 3
