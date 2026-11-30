"""Matching what a caller says (via speech-to-text) against a policy: no DB, no cost."""

from app.voice.store import names_match, phone_digits, province_code


def test_province_names_codes_and_french_forms() -> None:
    assert province_code("Ontario") == "ON"
    assert province_code("on.") == "ON"
    assert province_code("Québec") == "QC"
    assert province_code("British Columbia") == "BC"
    assert province_code("Colombie-Britannique") == "BC"
    assert province_code("Île-du-Prince-Édouard") == "PE"
    assert province_code("Toronto") is None
    assert province_code("") is None


def test_phone_numbers_in_any_spoken_format() -> None:
    assert phone_digits("(416) 555-0193") == "4165550193"
    assert phone_digits("+1 416 555 0193") == "4165550193"
    assert phone_digits("4165550193") == "4165550193"
    assert phone_digits("555 0193") == ""  # too short to identify anyone


def test_names_allow_small_transcription_slips_only() -> None:
    assert names_match("Jordan Rivera", "Jordan Rivera")
    assert names_match("jordan rivera", "Jordan Rivera")
    assert names_match("Jordon Rivera", "Jordan Rivera")  # one letter off
    assert names_match("Hélène Côté", "Helene Cote")  # accents ignored
    assert not names_match("Priya Nair", "Jordan Rivera")
    assert not names_match("Jordan", "Jordan Rivera")  # first name alone isn't enough
    assert not names_match("", "Jordan Rivera")
