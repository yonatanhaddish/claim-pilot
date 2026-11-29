"""Code-level escalation rules for phone calls (English and French)."""

import pytest

from app.voice.escalation import detect_escalation


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("I'm hurt", "injury"),
        ("My neck hurts a lot", "injury"),
        ("my daughter broke her wrist", "injury"),
        ("we had to call an ambulance", "injury"),
        ("No police came. My arm is bleeding.", "injury"),  # the negation is in another sentence
        ("Je suis blessé", "injury"),
        ("j'ai mal au dos", "injury"),
        ("I'm still at the scene, on the 401", "at_scene"),
        ("je suis encore sur place", "at_scene"),
        ("Can I talk to a real person?", "human_request"),
        ("agent please", "human_request"),
        ("je veux parler à quelqu'un", "human_request"),
        ("I have a question about my bill", "out_of_scope"),
        ("I want to cancel my policy", "out_of_scope"),
        ("c'est pour ma facture", "out_of_scope"),
    ],
)
def test_escalates(text: str, reason: str) -> None:
    found = detect_escalation(text)
    assert found is not None and found.reason == reason


@pytest.mark.parametrize(
    "text",
    [
        "Nobody was hurt.",
        "No one was injured, thankfully",
        "I wasn't hurt and the other driver wasn't either",
        "We didn’t need an ambulance",  # curly apostrophe
        "Personne n'a été blessé",
        "Il n'y a pas de blessés",
        "Someone rear-ended me at a red light on Queen Street yesterday.",
        "My policy number is AUT-4821-0093 and my postal code is M5V 2T6",
    ],
)
def test_does_not_escalate(text: str) -> None:
    assert detect_escalation(text) is None


def test_injury_is_the_most_urgent_reason() -> None:
    found = detect_escalation("I want an agent, my passenger is bleeding")
    assert found is not None and found.reason == "injury"
