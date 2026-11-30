from __future__ import annotations

import pytest

from src import make_rules
from src.helpers.rules_text import ALL_RULES, ENGLISH, FRENCH, ITALIAN, Rules


def test_three_languages_have_the_same_twelve_sections():
    assert [len(rules.sections) for rules in ALL_RULES] == [12, 12, 12]
    assert len({rules.filename for rules in ALL_RULES}) == 3


@pytest.mark.parametrize("rules", ALL_RULES, ids=lambda rules: rules.code)
def test_rules_describe_the_cards_as_printed(rules):
    text = " ".join(body for _, body in rules.sections)
    for fragment in ("124", "30", "90", "QR", "+3", "+2"):
        assert fragment in text
    assert "8 " not in text.split("124")[0][-40:]  # no more "8 habitat cards"
    lowered = text.lower()
    # the old wording about four separate list cards must be gone
    for stale in ("matching species-list card", "carte liste d'espèces", "carta elenco"):
        assert stale not in lowered


def test_key_numbers_survive_translation():
    for rules, points in (
        (ENGLISH, ("Rocky shores 1", "Sandy bottoms 2", "Open water 2", "Posidonia 3")),
        (ITALIAN, ("Rocce 1", "Fondi sabbiosi 2", "Acque libere 2", "Posidonia 3")),
        (FRENCH, ("Côtes rocheuses 1", "Fonds sableux 2", "Pleine eau 2", "Posidonie 3")),
    ):
        text = " ".join(body for _, body in rules.sections)
        for item in points:
            assert item in text


def test_pdf_is_written_on_one_page_and_overflow_is_reported(tmp_path):
    for rules in ALL_RULES:
        out = tmp_path / rules.filename
        assert make_rules.build_rules_pdf(rules, out) == 1
        assert out.stat().st_size > 1000
    assert not list(tmp_path.glob("*.tmp"))
    sections = tuple(("H", "mot " * 400) for _ in range(12))
    too_long = Rules("x", "x.pdf", "T", "S", sections, "n", "t")
    with pytest.raises(ValueError):
        make_rules.build_rules_pdf(too_long, tmp_path / "long.pdf")


def test_original_sheet_is_backed_up_once(tmp_path):
    sheet = tmp_path / "rules.pdf"
    sheet.write_bytes(b"original")
    backups = tmp_path / "backup"
    assert make_rules.backup_original(sheet, backups) is True
    sheet.write_bytes(b"regenerated")
    assert make_rules.backup_original(sheet, backups) is False  # keeps the first version
    assert (backups / "rules.pdf").read_bytes() == b"original"


EASY_HEADINGS = {"en": "EASY MODE", "it": "MODALITÀ FACILE", "fr": "MODE FACILE"}


@pytest.mark.parametrize("rules", ALL_RULES, ids=lambda rules: rules.code)
def test_easy_mode_section_exists_in_every_language(rules):
    matches = [body for heading, body in rules.sections
               if heading.startswith(EASY_HEADINGS[rules.code])]
    assert len(matches) == 1
    assert "30" in matches[0] and "QR" in matches[0]
