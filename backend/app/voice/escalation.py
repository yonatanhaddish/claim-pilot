"""When a phone call must go to a human, decided in code (English and French).

The voice agent's prompt also tells it to escalate, but a prompt is a request,
not a guarantee. This check runs on every transcribed caller sentence and
forces the handoff, so "I'm hurt" escalates even if the model misses it.

Reasons, most urgent first:
    injury         someone is hurt, in pain, bleeding, needs an ambulance/hospital
    at_scene       the caller is still at the scene of the accident (safety first)
    human_request  the caller asks for an agent / a person
    out_of_scope   billing, payments, cancellations: not a claims-intake matter

Negation is handled for injuries: "nobody was hurt" or "personne n'est blessé"
must NOT escalate, "my neck hurts" must. The check looks a few words back from
the injury word for "no / nobody / not / n't / personne / aucun / pas".
"""

import re
import unicodedata
from dataclasses import dataclass

_INJURY = re.compile(
    r"\b(hurt|hurts|injur(?:y|ies|ed)|bleed(?:ing)?|blood|ambulance|hospital|unconscious"
    r"|broke (?:my|her|his|their) \w+|pain|concussion|whiplash"
    r"|bless[ée]e?s?|blessure|saign\w*|h[oô]pital|douleur|mal (?:au|a la|aux)|inconscient)\b",
    re.IGNORECASE,
)
# "no one", "nobody", "not", "n't", "never", "without" ... and French equivalents.
_NEGATION = re.compile(
    r"\b(no|nobody|none|not|never|without|wasn't|weren't|isn't|aren't|didn't|nobody's"
    r"|personne|aucun|aucune|pas|ni|sans)\b|n't\b|\bno one\b",
    re.IGNORECASE,
)
_AT_SCENE = re.compile(
    r"\b(still at the scene|still on the (?:road|highway|side of the road)|right now on the"
    r"|i'?m (?:still )?(?:stuck|stranded) (?:on|at)|encore sur (?:place|les lieux)"
    r"|toujours sur (?:place|les lieux)|sur le bord de la route)\b",
    re.IGNORECASE,
)
_HUMAN = re.compile(
    r"\b(agent|human|real person|representative|operator|speak to (?:a |an )?(?:person|someone)"
    r"|talk to (?:a |an )?(?:person|someone)|vrai(?:e)? personne|un humain|un agent"
    r"|parler [àa] quelqu'un|un conseiller|une conseill[eè]re)\b",
    re.IGNORECASE,
)
_OUT_OF_SCOPE = re.compile(
    r"\b(bill|billing|invoice|payment|pay my|premium|cancel|cancellation|refund"
    r"|facture|facturation|paiement|prime|annuler|annulation|rembours\w*)\b",
    re.IGNORECASE,
)

NEGATION_WINDOW = 4  # words before the injury word that can negate it


@dataclass(frozen=True)
class Escalation:
    reason: str  # injury | at_scene | human_request | out_of_scope
    matched: str  # the words that triggered it (for the audit log)


def _plain(text: str) -> str:
    # Normalize curly apostrophes so "didn’t" and "didn't" match the same way.
    return unicodedata.normalize("NFC", text).replace("’", "'")


def _injury(text: str) -> str | None:
    for match in _INJURY.finditer(text):
        before = text[: match.start()].split()[-NEGATION_WINDOW:]
        # A sentence boundary resets the window: "No police. My arm hurts."
        joined = " ".join(before)
        joined = re.split(r"[.!?;]", joined)[-1]
        if not _NEGATION.search(joined):
            return match.group(0)
    return None


def detect_escalation(caller_text: str) -> Escalation | None:
    """The most urgent reason to hand this call to a human, or None."""
    text = _plain(caller_text)
    if hit := _injury(text):
        return Escalation("injury", hit)
    for reason, pattern in (
        ("at_scene", _AT_SCENE),
        ("human_request", _HUMAN),
        ("out_of_scope", _OUT_OF_SCOPE),
    ):
        if match := pattern.search(text):
            return Escalation(reason, match.group(0))
    return None
