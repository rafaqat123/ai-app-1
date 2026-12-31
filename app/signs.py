"""Danger signs that the practitioner ticks, and a check that none was missed."""

import re

SIGNS = {
    "chest_pain": "Chest pain",
    "chest_pain_severe": "Chest pain with sweating or breathlessness, or spreading to arm, back or jaw",
    "breathless": "Breathlessness",
    "breathless_severe": "Severe breathlessness",
    "back_pain": "Back pain",
    "numbness": "Numbness",
    "weakness": "Weakness",
    "vision_change": "Change in vision",
    "speech": "Difficulty speaking",
    "stroke": "Sudden face drooping, arm or leg weakness, trouble speaking or loss of vision",
    "fainting": "Fainting",
    "confusion": "New confusion",
    "seizure": "Seizure",
    "self_harm": "Thoughts of self-harm",
    "heavy_bleeding": "Heavy bleeding",
    "vomiting_blood": "Vomiting blood",
    "black_stools": "Black stools",
    "abdominal_pain": "Severe abdominal pain",
    "vaginal_bleeding": "Vaginal bleeding in pregnancy",
    "hard_to_wake": "Hard to wake",
    "pale_blue": "Pale, mottled or blue skin",
    "chest_indrawing": "Chest indrawing",
    "rash": "Rash that does not fade when pressed",
    "stiff_neck": "Stiff neck",
    "fontanelle": "Bulging fontanelle",
}

# If the notes use one of these phrases, one of its signs must be ticked.
# This is only a safety net: it knows English phrases, and a list cannot be complete.
PHRASES = {
    r"chest pain": ("chest_pain", "chest_pain_severe"),
    r"slurred speech|(?:trouble|difficulty) speaking": ("speech", "stroke"),
    r"(?:arm|leg|face|sided) (?:weakness|paralysis)|face droop\w*": ("weakness", "stroke"),
    r"loss of vision|lost vision|sudden blindness": ("vision_change", "stroke"),
    r"black stools?": ("black_stools",),
    r"vomit\w* blood": ("vomiting_blood",),
    r"heavy bleeding": ("heavy_bleeding",),
    r"faint(?:ed|ing)": ("fainting",),
    r"seizures?|convulsions?": ("seizure",),
    r"confusion|confused": ("confusion",),
    r"suicid\w*|self[- ]harm": ("self_harm",),
    r"severe breathlessness": ("breathless_severe",),
    r"stiff neck": ("stiff_neck",),
}
NEGATED = re.compile(r"\b(?:no|not|without|denies|never)\b[^.;,]{0,30}$")


def unticked_signs(text: str, ticked: list[str]) -> list[str]:
    """Phrases in the notes that no ticked sign explains."""
    text = text.lower()
    found = []
    for pattern, signs in PHRASES.items():
        if set(signs) & set(ticked):
            continue
        for match in re.finditer(rf"\b(?:{pattern})\b", text):
            if not NEGATED.search(text[: match.start()]):
                found.append(match.group())
                break
    return found
