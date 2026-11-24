import pytest

from app.pii import mask


@pytest.mark.parametrize(
    ("text", "secret", "kind"),
    [
        ("email me at sam.t@example.com please", "sam.t@example.com", "EMAIL"),
        ("call 416-555-0142", "416-555-0142", "PHONE"),
        ("call (416) 555 0142", "(416) 555 0142", "PHONE"),
        ("call +1 514.555.0199", "+1 514.555.0199", "PHONE"),
        ("policy AUT-4821-0093", "AUT-4821-0093", "POLICY"),
        ("my policy number is 99887766", "99887766", "POLICY"),
        ("postal code M4C 1B5", "M4C 1B5", "POSTAL"),
        ("code postal h2x1y4", "h2x1y4", "POSTAL"),
        ("plate CBRT 482", "CBRT 482", "PLATE"),
        ("licence plate: 8ABC123", "8ABC123", "PLATE"),
        ("a car with BXKP 117 drove off", "BXKP 117", "PLATE"),
        ("plaque d'immatriculation FGH 2K9", "FGH 2K9", "PLATE"),
        ("Hi, this is Jordan Rivera calling", "Jordan Rivera", "NAME"),
        ("my name is Priya Nair", "Priya Nair", "NAME"),
        ("Caller Sam Tran reports", "Sam Tran", "NAME"),
        ("spoke to Mr. Smith", "Smith", "NAME"),
        ("Bonjour, je m'appelle Marie Tremblay", "Marie Tremblay", "NAME"),
    ],
)
def test_masks_each_kind(text: str, secret: str, kind: str) -> None:
    result = mask(text)
    assert secret not in result.masked_text
    assert f"[{kind}_1]" in result.masked_text
    assert result.mapping[f"[{kind}_1]"] == secret


@pytest.mark.parametrize(
    "text",
    [
        "Accident on 2026-11-20 at 17:30.",
        "The repair quote was $3,800 and the deductible $500.",
        "This is the second time this happened.",
        "Police attended at Queen St W and Spadina.",
        "My 2019 Honda Civic was hit.",
    ],
)
def test_leaves_non_personal_text_alone(text: str) -> None:
    assert mask(text).masked_text == text


def test_same_value_gets_same_placeholder() -> None:
    result = mask("Call 416-555-0142. Again: 416-555-0142. Or 647-555-0100.")
    assert result.masked_text == "Call [PHONE_1]. Again: [PHONE_1]. Or [PHONE_2]."


def test_later_first_name_mentions_are_masked() -> None:
    result = mask("This is Jordan Rivera. Jordan was driving.")
    assert "Jordan" not in result.masked_text


def test_unmask_round_trip() -> None:
    text = "This is Jordan Rivera, call 416-555-0142, plate CBRT 482, email j@x.ca"
    result = mask(text)
    assert result.unmask(result.masked_text) == text


def test_unmask_handles_ten_plus_placeholders() -> None:
    phones = " ".join(f"416-555-01{n:02d}" for n in range(11))
    result = mask(phones)
    assert "[PHONE_11]" in result.masked_text
    assert result.unmask(result.masked_text) == phones


def test_counts() -> None:
    result = mask("call 416-555-0142 or 647-555-0100, email a@b.ca")
    assert result.counts() == {"PHONE": 2, "EMAIL": 1}


def test_known_limit_name_without_cue_is_not_masked() -> None:
    """Documented limitation: no context cue, name stays. Kept as a test so it's visible."""
    assert "Jordan" in mask("Jordan hit my car").masked_text
