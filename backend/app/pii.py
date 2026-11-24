"""Mask personal data before any text is sent to an LLM.

    "Call Jordan Rivera at 416-555-0142"  →  "Call [NAME_1] at [PHONE_1]"

`mask()` returns the masked text plus a mapping ({"[PHONE_1]": "416-555-0142"}),
so values can be restored for display with `MaskResult.unmask()`.

How it works: one regex per kind of data, applied in a fixed order, most
specific first (an email contains things that look like names, a policy number
contains digits that could look like a phone). The same original value always
gets the same placeholder, so the LLM can still tell "the same phone number
appears twice".

Limits (be honest about these in interviews):
- Names are found only from context cues ("my name is", "this is", "caller",
  "Mr./Ms./Dr.", "je m'appelle"). A name with no cue, e.g. "Jordan hit my car",
  is NOT masked. A production system would add an NER model (spaCy, Presidio).
- Once a full name is found, standalone first/last-name mentions are masked with
  the same placeholder, so restoring turns "Jordan" into "Jordan Rivera".
- Licence plates: only with a cue word ("plate", "plaque") or in the Ontario
  format ABCD 123. Other provinces' formats without a cue are missed.
- Street addresses are NOT masked: the claim location is needed for analysis.
- Regexes can over-mask (a 10-digit reference number looks like a phone).
  Over-masking is the safe failure direction.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field

# --- patterns ----------------------------------------------------------------

EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")

# Synthetic format used in this project, e.g. AUT-4821-0093 ...
POLICY_FORMAT = re.compile(r"\b[A-Z]{2,4}-\d{4}-\d{4}\b")
# ... or anything containing a digit right after "policy (number|no|#)" / "police d'assurance".
POLICY_CONTEXT = re.compile(
    r"(?i:\bpolicy(?:\s+(?:number|no\.?|num(?:ber)?|#))?|police\s+d'assurance)"
    r"\s*(?i:is\s+|est\s+|[:#]\s*)?"
    r"(?=[A-Za-z0-9-]*\d)([A-Za-z0-9][A-Za-z0-9-]{4,})"
)

# Canadian postal code: letter-digit-letter digit-letter-digit (some letters never used).
POSTAL = re.compile(
    r"\b[ABCEGHJ-NPRSTVXY]\d[ABCEGHJ-NPRSTV-Z][ -]?\d[ABCEGHJ-NPRSTV-Z]\d\b", re.IGNORECASE
)

# North American numbers: 416-555-0142, (416) 555 0142, +1 416.555.0142, 4165550142
PHONE = re.compile(r"(?<![\d-])(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}(?![\d-])")

PLATE_CONTEXT = re.compile(
    r"(?i:\b(?:licen[cs]e\s+)?plate(?:\s+(?:number|no\.?|#))?|\bplaque(?:\s+d'immatriculation)?)"
    r"\s*(?:is\s+|:\s*|#\s*)?"
    r"(?=[A-Za-z0-9 -]{0,8}\d)([A-Za-z0-9]{2,4}[ -]?[A-Za-z0-9]{2,4})\b"
)
PLATE_ONTARIO = re.compile(r"\b[A-Z]{4} ?\d{3}\b")  # uppercase only: ABCD 123

_NAME_WORD = r"[A-Z][a-zà-ÿ'’-]+"
NAME_CONTEXT = re.compile(
    r"(?:\b(?i:my\s+name\s+is|this\s+is|name\s*:|caller(?:\s+is)?|insured(?:\s+is)?|"
    r"je\s+m'appelle|mon\s+nom\s+est)\s+"
    r"|\b(?:Mr|Mrs|Ms|Miss|Dr|Mme|M)\.?\s+)"
    rf"({_NAME_WORD}(?:\s+{_NAME_WORD}){{0,2}})"
)
# Words that follow "this is" but are not names.
_NOT_NAMES = {"The", "A", "An", "My", "Our", "It", "Not", "Just", "About", "Regarding"}


# --- result --------------------------------------------------------------------


@dataclass
class MaskResult:
    masked_text: str
    mapping: dict[str, str] = field(default_factory=dict)  # placeholder → original

    def unmask(self, text: str) -> str:
        """Put original values back (e.g. in evidence quotes, for display)."""
        # Longest placeholders first so [NAME_10] isn't hit by [NAME_1].
        for placeholder in sorted(self.mapping, key=len, reverse=True):
            text = text.replace(placeholder, self.mapping[placeholder])
        return text

    def counts(self) -> dict[str, int]:
        """How many distinct values of each kind were masked, e.g. {"PHONE": 1}."""
        result: dict[str, int] = {}
        for placeholder in self.mapping:
            kind = placeholder.strip("[]").rsplit("_", 1)[0]
            result[kind] = result.get(kind, 0) + 1
        return result


class _Masker:
    def __init__(self, text: str) -> None:
        self.text = text
        self.mapping: dict[str, str] = {}
        self._by_value: dict[tuple[str, str], str] = {}
        self._counters: dict[str, int] = {}

    def placeholder(self, kind: str, value: str) -> str:
        key = (kind, value.casefold())
        if key not in self._by_value:
            self._counters[kind] = self._counters.get(kind, 0) + 1
            ph = f"[{kind}_{self._counters[kind]}]"
            self._by_value[key] = ph
            self.mapping[ph] = value
        return self._by_value[key]

    def apply(
        self,
        kind: str,
        pattern: re.Pattern[str],
        group: int = 0,
        keep: Callable[[str], bool] = lambda _: True,
    ) -> list[str]:
        """Replace matches (or just capture `group`) with placeholders."""
        found: list[str] = []

        def replace(match: re.Match[str]) -> str:
            value = match.group(group)
            if not keep(value):
                return match.group(0)
            found.append(value)
            start, end = match.start(group) - match.start(0), match.end(group) - match.start(0)
            whole = match.group(0)
            return whole[:start] + self.placeholder(kind, value) + whole[end:]

        self.text = pattern.sub(replace, self.text)
        return found


def _is_name(candidate: str) -> bool:
    return candidate.split()[0] not in _NOT_NAMES


def mask(text: str) -> MaskResult:
    m = _Masker(text)
    m.apply("EMAIL", EMAIL)
    m.apply("POLICY", POLICY_FORMAT)
    m.apply("POLICY", POLICY_CONTEXT, group=1)
    m.apply("POSTAL", POSTAL)
    m.apply("PHONE", PHONE)
    m.apply("PLATE", PLATE_CONTEXT, group=1)
    m.apply("PLATE", PLATE_ONTARIO)
    names = m.apply("NAME", NAME_CONTEXT, group=1, keep=_is_name)

    # Mask later standalone mentions of the parts of each found full name.
    for full_name in names:
        placeholder = m.placeholder("NAME", full_name)
        for part in full_name.split():
            if len(part) >= 3:
                m.text = re.sub(rf"\b{re.escape(part)}\b", placeholder, m.text)

    return MaskResult(masked_text=m.text, mapping=m.mapping)
