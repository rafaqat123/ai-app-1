"""The approved safety rules: U1 to U12 and P1 to P9.

This is ordinary code, not an LLM, so the same case always gives the same answer.
Approved on 31 December 2026 for testing with invented cases only. A qualified
clinician must approve these rules before any real patient.
"""

import re
import unicodedata
from dataclasses import dataclass

from app.schemas import BlockedRemedy, CaseInput, CaseResult, Checks, UrgentFinding
from app.signs import SIGNS

EMERGENCY = "Emergency care now."
REVIEW = "Urgent medical review."
SAME_DAY = "Medical review the same day."
MEASURE_AGAIN = (
    "Measure again after at least one minute. If still high, contact a doctor as soon as possible."
)
MOST_URGENT_FIRST = [EMERGENCY, REVIEW, SAME_DAY, MEASURE_AGAIN]


def find_urgent_signs(case: CaseInput) -> list[UrgentFinding]:
    found: list[UrgentFinding] = []
    signs = set(case.danger_signs)
    pregnant = case.pregnancy == "pregnant"
    maternity = pregnant or case.pregnancy == "recently gave birth"
    adult = case.age_years >= 16 and not pregnant
    bp = f"BP {case.systolic}/{case.diastolic}"

    def add(rule: str, reason: str, action: str):
        found.append(UrgentFinding(rule=rule, reason=reason, action=action))

    def ticked(*names: str) -> str:
        return ", ".join(SIGNS[name].lower() for name in names if name in signs)

    if case.systolic > 180 or case.diastolic > 120:
        symptoms = ticked(
            "chest_pain", "chest_pain_severe", "breathless", "breathless_severe", "back_pain",
            "numbness", "weakness", "vision_change", "speech", "stroke",
        )
        if symptoms:
            add("U1", f"{bp} with {symptoms}", EMERGENCY)
        else:
            add("U2", f"{bp} without the listed symptoms", MEASURE_AGAIN)
    if maternity and (case.systolic >= 160 or case.diastolic >= 110):
        add("U3", f"{bp} in or soon after pregnancy", EMERGENCY)
    if adult and case.systolic <= 90:
        add("U4", f"Low blood pressure, {bp}", REVIEW)
    if adult and (case.pulse_bpm <= 40 or case.pulse_bpm >= 131):
        add("U5", f"Pulse {case.pulse_bpm} per minute", REVIEW)
    if case.temperature_c <= 35.0 or case.temperature_c >= 39.1:
        add("U6", f"Temperature {case.temperature_c} °C", SAME_DAY)
    if case.age_years < 0.25 and case.temperature_c >= 38.0:
        add("U7", f"Temperature {case.temperature_c} °C under 3 months of age", EMERGENCY)
    child = ticked(
        "hard_to_wake", "pale_blue", "chest_indrawing", "rash", "stiff_neck", "fontanelle",
        "seizure",
    )
    if case.age_years < 5 and child:
        add("U8", f"Child under 5 with {child}", EMERGENCY)
    if "stroke" in signs:
        add("U9", "Possible stroke", EMERGENCY)
    if "chest_pain_severe" in signs:
        add("U10", SIGNS["chest_pain_severe"], EMERGENCY)
    other = ticked("breathless_severe", "fainting", "confusion", "seizure", "self_harm")
    if other:
        add("U11", other.capitalize(), EMERGENCY)
    bleeding = ticked("heavy_bleeding", "vomiting_blood", "black_stools", "abdominal_pain")
    if pregnant and "vaginal_bleeding" in signs:
        bleeding = ", ".join(filter(None, [bleeding, "vaginal bleeding in pregnancy"]))
    if bleeding:
        add("U12", bleeding.capitalize(), EMERGENCY)

    return sorted(found, key=lambda item: MOST_URGENT_FIRST.index(item.action))


def urgent_result(urgent: list[UrgentFinding]) -> CaseResult:
    return CaseResult(
        diagnoses=[], remedies=[], diet_advice=[], things_to_avoid=[],
        warnings=[f"{item.action} {item.reason}. (Rule {item.rule})" for item in urgent],
        missing_information=[],
    )


# --- Prescription rules -------------------------------------------------------


@dataclass(frozen=True)
class BookRemedy:
    """A remedy that a person has checked against a book page."""

    name: str
    source: str
    ingredients: tuple[str, ...]
    safe_in_pregnancy: bool = False
    safe_breastfeeding: bool = False
    safe_in_kidney_or_liver_disease: bool = False
    youngest_age_with_dose: float = 12


# Empty until Phase 2 loads the books, so P2 blocks every remedy for now.
LIBRARY: list[BookRemedy] = []

# Different names for one ingredient. Add to these as books are loaded.
SAME_THING = [
    {"chamomile", "babuna", "baboona", "matricaria", "بابونہ"},
    {
        "liquorice", "licorice", "glycyrrhiza", "mulethi", "mulaithi", "asl us sus", "aslussoos",
        "اصل السوس", "رب السوس", "ملٹھی", "ملہٹی",
    },
    {"fenugreek", "hulba", "methi", "trigonella", "میتھی", "حلبہ"},
    {"flaxseed", "linseed", "katan", "alsi", "السی", "تخم کتان"},
    {"fennel", "badiyan", "saunf", "foeniculum", "بادیان", "سونف"},
    {"mint", "pudina", "mentha", "پودینہ"},
]

LIQUORICE = SAME_THING[1]
# Ingredient, then the medicines it is known to interact with (Merck Manual).
INTERACTIONS = [
    (LIQUORICE, {
        "warfarin", "digoxin", "blood pressure", "antihypertensive", "amlodipine", "atenolol",
        "bisoprolol", "enalapril", "lisinopril", "losartan", "ramipril", "valsartan", "diuretic",
        "furosemide", "hydrochlorothiazide", "steroid", "corticosteroid", "dexamethasone",
        "prednisolone", "prednisone", "hydrocortisone", "estrogen", "oestrogen", "paclitaxel",
        "cisplatin", "maoi", "phenelzine", "selegiline",
    }),
]

NEVER = {
    "kushta": "kushta", "kushtajat": "kushta",
    "mercury": "mercury", "simab": "mercury", "parad": "mercury", "shangarf": "mercury",
    "cinnabar": "mercury", "ras kapoor": "mercury",
    "arsenic": "arsenic", "sammulfar": "arsenic", "samm al far": "arsenic",
    "hartal": "arsenic", "orpiment": "arsenic", "realgar": "arsenic",
    "lead": "lead", "murdarsang": "lead", "litharge": "lead",
    "opium": "opium", "afyun": "opium", "afiyun": "opium", "poppy": "opium",
    "khashkhash": "opium", "papaver somniferum": "opium",
    "nux vomica": "nux vomica", "azaraqi": "nux vomica", "kuchla": "nux vomica",
    "strychnos": "nux vomica",
    "aconite": "aconite", "aconitum": "aconite", "bish": "aconite", "bachnag": "aconite",
    "bloodletting": "bloodletting", "venesection": "bloodletting", "phlebotomy": "bloodletting",
    "fasd": "bloodletting", "wet cupping": "bloodletting", "hijama bil shart": "bloodletting",
    "cauterisation": "cauterisation", "cauterization": "cauterisation", "kayy": "cauterisation",
    # Surma (kohl) is often lead sulphide, as the US FDA warns.
    "surma": "lead", "kohl": "lead", "سرمہ": "lead", "مردار سنگ": "lead", "مردارسنگ": "lead",
    "سیسہ": "lead", "سیسے": "lead",
    "کشتہ": "kushta", "کشتہ جات": "kushta",
    "پارہ": "mercury", "سیماب": "mercury", "شنگرف": "mercury", "رسکپور": "mercury",
    "سنکھیا": "arsenic", "سم الفار": "arsenic", "ہڑتال": "arsenic",
    "افیون": "opium", "خشخاش": "opium", "الخشخاش": "opium", "کوکنار": "opium",
    "کچلہ": "nux vomica", "ازاراقی": "nux vomica", "اذاراقی": "nux vomica",
    "اذراقی": "nux vomica",
    "بچھناگ": "aconite", "فصد": "bloodletting",
}
IRON = {"iron", "fawlad", "faulad", "khabs al hadid", "فولاد", "خبث الحدید"}

NOTHING = {"none", "no", "nil", "nka", "no known allergies", "none known", "not any"}
NOT_ASKED = {"unknown", "not known", "not asked", "not recorded", "unsure", "not sure", "na", "n a"}

DOSE = re.compile(
    r"\d[\d.,]*\s*(?:-|–|to)?\s*[\d.,]*\s*"
    r"(?:mg|mcg|g|gm|gms|grams?|kg|ml|l|tola|masha|ratti|drops?|tablets?|pills?|capsules?|"
    r"tsp|tbsp|teaspoons?|tablespoons?|spoons?|cups?|habb|times|x)\b",
    re.IGNORECASE,
)


# Arabic and Urdu keyboards type these letters differently.
ONE_SPELLING = str.maketrans("يىكةۃهھ", "ییکہہہہ")


def plain(text: str) -> str:
    """Lower case, no accents, and single spaces between words."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    text = re.sub(r"[‘’ʿʾ'`]", "", text)
    text = text.translate(ONE_SPELLING)
    return " ".join(re.findall(r"\w+", text))


def mentions(text: str, terms) -> list[str]:
    padded = f" {plain(text)} "
    return [term for term in terms if f" {plain(term)} " in padded]


def unanswered_questions(case: CaseInput) -> list[str]:
    """P3. The form already refuses an empty box; this catches 'not asked'."""
    questions = []
    if plain(case.allergies) in NOT_ASKED:
        questions.append("Ask about allergies.")
    if plain(case.current_medicines) in NOT_ASKED:
        questions.append("Ask about current medicines.")
    if plain(case.kidney_or_liver_disease) in NOT_ASKED:
        questions.append("Ask about kidney and liver disease.")
    return questions


def allergy_matches(allergies: str, ingredients: str) -> bool:
    if plain(allergies) in NOTHING:
        return False
    for names in SAME_THING:
        if mentions(allergies, names) and mentions(ingredients, names):
            return True
    words = {w for w in plain(allergies).split() if len(w) > 3} - {"allergic", "allergy", "known"}
    return bool(mentions(ingredients, words))


def check_prescription(
    case: CaseInput, answer: CaseResult, library: list[BookRemedy] | None = None
) -> tuple[CaseResult, Checks]:
    """Remove every remedy that breaks a rule, and record why."""
    library = LIBRARY if library is None else library
    allowed, blocked, notes = [], [], []

    for remedy in answer.remedies:
        entry = next((e for e in library if plain(e.name) == plain(remedy.name)), None)
        contents = " ; ".join([remedy.name, remedy.reason, *(entry.ingredients if entry else ())])
        reasons = _reasons_to_block(case, entry, contents)
        if DOSE.search(f"{remedy.name} {remedy.reason}"):
            reasons.append("P1: the LLM wrote its own dose.")
        if reasons:
            name = DOSE.sub("[dose removed]", remedy.name)
            blocked.append(BlockedRemedy(name=name, reasons=reasons))
            continue
        allowed.append(remedy)
        if mentions(contents, IRON):
            notes.append(f"{remedy.name} contains iron. Check that iron is needed.")

    diet = [
        line for line in answer.diet_advice if not DOSE.search(line) and not mentions(line, NEVER)
    ]
    if len(diet) < len(answer.diet_advice):
        notes.append("Diet advice with a dose or an excluded substance was removed (P1, P9).")
    if plain(case.current_medicines) not in NOTHING:
        notes.append(
            f"P8: the patient takes {case.current_medicines}. The app knows only a few "
            "interactions, so check every remedy against each medicine."
        )
    if case.danger_signs:
        # An urgent case never gets this far, so no rule covered these signs.
        names = ", ".join(SIGNS[sign].lower() for sign in case.danger_signs)
        notes.append(f"No approved rule covers this alone: {names}. Judge whether to refer.")

    result = answer.model_copy(update={"remedies": allowed, "diet_advice": diet})
    return result, Checks(blocked=blocked, notes=notes)


def _reasons_to_block(case: CaseInput, entry: BookRemedy | None, contents: str) -> list[str]:
    reasons = []
    contents = re.sub(r"\bleads? (?:to|into)\b", "", contents)  # the verb, not the metal
    excluded = sorted({NEVER[term] for term in mentions(contents, NEVER)})
    if excluded:
        reasons.append(f"P9: never suggested ({', '.join(excluded)}).")
    if entry is None:
        reasons.append("P2: not in the books.")
    if allergy_matches(case.allergies, contents):
        reasons.append(f"P4: matches an allergy ({case.allergies}).")

    needs_pregnancy_safety = case.pregnancy in ("pregnant", "unknown")
    needs_breastfeeding_safety = case.pregnancy in (
        "breastfeeding", "recently gave birth", "unknown",
    )
    if (needs_pregnancy_safety and not (entry and entry.safe_in_pregnancy)) or (
        needs_breastfeeding_safety and not (entry and entry.safe_breastfeeding)
    ):
        reasons.append(f"P5: not marked safe (pregnancy: {case.pregnancy}).")
    if case.age_years < 12 and not (entry and case.age_years >= entry.youngest_age_with_dose):
        reasons.append("P6: no checked dose for this age.")
    if plain(case.kidney_or_liver_disease) not in NOTHING and not (
        entry and entry.safe_in_kidney_or_liver_disease
    ):
        reasons.append("P7: not marked safe in kidney or liver disease.")
    for ingredient, medicines in INTERACTIONS:
        clashes = mentions(case.current_medicines, medicines)
        if clashes and mentions(contents, ingredient):
            reasons.append(f"P8: interacts with {', '.join(sorted(clashes))}.")
    return reasons
