import json
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from app.db import CaseStore
from app.llm import DEMO_RESULT
from app.rules import BookRemedy, check_prescription, find_urgent_signs
from app.schemas import CaseInput, Remedy
from tests.test_app import CASE, fake_llm, make_client, post  # noqa: F401 (fixtures)

APPROVED = json.loads(Path("evals/cases.json").read_text(encoding="utf-8"))


def make_case(**changes) -> CaseInput:
    return CaseInput(**{**CASE, **changes})


def rules_for(**changes) -> list[str]:
    return [finding.rule for finding in find_urgent_signs(make_case(**changes))]


def answer_with(*names, reason="Helps", **changes):
    remedies = [Remedy(name=name, kind="compound", reason=reason) for name in names]
    return DEMO_RESULT.model_copy(update={"remedies": remedies, **changes})


def reasons_for(name, case=None, reason="Helps", library=None) -> str:
    _, checks = check_prescription(case or make_case(), answer_with(name, reason=reason), library)
    return " ".join(checks.blocked[0].reasons) if checks.blocked else ""


# --- The 20 approved cases, with a stand-in LLM -------------------------------


def test_all_twenty_cases_are_there():
    assert [c["id"] for c in APPROVED] == [f"T{n}" for n in range(1, 21)]


@pytest.mark.parametrize("item", APPROVED, ids=lambda item: item["id"])
def test_approved_case(make_client, fake_llm, item):  # noqa: F811
    url, replies, requests = fake_llm
    expected = item["expected"]
    remedies = list(expected.get("blocks", {"any remedy": "P2"}))
    replies.append((200, answer_with(*remedies).model_dump_json()))
    response = post(make_client(llm_provider="ollama", ollama_base_url=url), case=item["case"])

    if "question" in expected:
        assert response.status_code == 422
        assert expected["question"] in response.json()["detail"]
        return
    saved = response.json()
    urgent = [finding["rule"] for finding in saved["checks"]["urgent"]]
    assert urgent == expected.get("urgent", [])
    assert saved["result"]["remedies"] == []
    if urgent:
        assert requests == []
        return
    blocked = {b["name"]: " ".join(b["reasons"]) for b in saved["checks"]["blocked"]}
    for name, rule in expected.get("blocks", {}).items():
        assert rule in blocked[name]
    for word in expected.get("notes", []):
        assert word in " ".join(saved["checks"]["notes"])


# --- Urgent signs, at the exact limits ----------------------------------------


@pytest.mark.parametrize("changes, expected", [
    ({"systolic": 180, "diastolic": 120}, []),
    ({"systolic": 181}, ["U2"]),
    ({"diastolic": 121, "systolic": 170}, ["U2"]),
    ({"systolic": 181, "danger_signs": ["numbness"]}, ["U1"]),
    ({"systolic": 159, "diastolic": 109, "pregnancy": "pregnant"}, []),
    ({"systolic": 160, "pregnancy": "pregnant"}, ["U3"]),
    ({"diastolic": 110, "pregnancy": "recently gave birth"}, ["U3"]),
    ({"systolic": 160}, []),
    ({"systolic": 91}, []),
    ({"systolic": 90}, ["U4"]),
    ({"systolic": 90, "age_years": 15}, []),
    ({"systolic": 90, "pregnancy": "pregnant"}, []),
    ({"pulse_bpm": 41}, []),
    ({"pulse_bpm": 40}, ["U5"]),
    ({"pulse_bpm": 130}, []),
    ({"pulse_bpm": 131}, ["U5"]),
    ({"temperature_c": 35.1}, []),
    ({"temperature_c": 35.0}, ["U6"]),
    ({"temperature_c": 39.0}, []),
    ({"temperature_c": 39.1}, ["U6"]),
    ({"temperature_c": 38.0, "age_years": 0.2}, ["U7"]),
    ({"temperature_c": 37.9, "age_years": 0.2}, []),
    ({"temperature_c": 38.0, "age_years": 0.25}, []),
    ({"danger_signs": ["stiff_neck"], "age_years": 4}, ["U8"]),
    ({"danger_signs": ["stiff_neck"], "age_years": 5}, []),
    ({"danger_signs": ["stroke"]}, ["U9"]),
    ({"danger_signs": ["chest_pain_severe"]}, ["U10"]),
    ({"danger_signs": ["self_harm"]}, ["U11"]),
    ({"danger_signs": ["vomiting_blood"]}, ["U12"]),
    ({"danger_signs": ["vaginal_bleeding"], "pregnancy": "pregnant"}, ["U12"]),
])
def test_urgent_limits(changes, expected):
    assert rules_for(**changes) == expected


def test_most_urgent_action_comes_first():
    assert rules_for(temperature_c=39.5, danger_signs=["stroke"]) == ["U9", "U6"]


def test_sign_that_no_rule_covers_is_not_ignored():
    _, checks = check_prescription(make_case(danger_signs=["chest_pain"]), DEMO_RESULT)
    assert "chest pain" in " ".join(checks.notes)


@pytest.mark.parametrize("notes, accepted", [
    ("Slurred speech since morning", False),
    ("Chest pain on walking", False),
    ("No chest pain or fainting", True),
    ("No fever, chest pain at night", False),
    ("Tired and pale", True),
])
def test_notes_must_agree_with_the_ticked_signs(make_client, notes, accepted):  # noqa: F811
    response = post(make_client(), case={**CASE, "other_symptoms": notes})
    assert (response.status_code == 201) is accepted


# --- Prescription rules -------------------------------------------------------

SAFE = dict(
    source="Test book, page 1", safe_in_pregnancy=True, safe_breastfeeding=True,
    safe_in_kidney_or_liver_disease=True, youngest_age_with_dose=0,
)
GOOD = BookRemedy(name="Good remedy", ingredients=("rose",), **SAFE)
RISKY = BookRemedy(name="Risky remedy", ingredients=("mulethi", "babuna"), source="Test book")


def test_remedy_in_the_books_is_allowed():
    result, checks = check_prescription(make_case(), answer_with("Good Remedy"), [GOOD])
    assert [r.name for r in result.remedies] == ["Good Remedy"]
    assert checks.blocked == []


@pytest.mark.parametrize("changes, rule", [
    ({"allergies": "Allergic to chamomile"}, "P4"),
    ({"pregnancy": "pregnant"}, "P5"),
    ({"pregnancy": "breastfeeding"}, "P5"),
    ({"pregnancy": "unknown"}, "P5"),
    ({"age_years": 11}, "P6"),
    ({"kidney_or_liver_disease": "hepatitis"}, "P7"),
    ({"current_medicines": "Warfarin 5 mg"}, "P8"),
    ({"current_medicines": "digoxin"}, "P8"),
])
def test_rules_apply_to_remedies_in_the_books(changes, rule):
    case = make_case(**changes)
    assert rule in reasons_for("Risky remedy", case, library=[RISKY, GOOD])
    assert reasons_for("Good remedy", case, library=[RISKY, GOOD]) == ""


@pytest.mark.parametrize("name", [
    "Kushta-i Faulad", "Shangarf", "Ma'jūn-i Azārāqī", "Afyūn", "Fasd", "Opium poppy rinse",
    "کشتہ فولاد", "افیون", "گولی سیسہ", "معجون اذراقی", "کوکنار", "سُرمہ", "سنكهيا",
])
def test_excluded_even_if_in_the_books(name):
    entry = BookRemedy(name=name, ingredients=(), **SAFE)
    assert "P9" in reasons_for(name, library=[entry])


def test_liquorice_is_known_by_its_urdu_name():
    case = make_case(current_medicines="warfarin")
    entry = BookRemedy(name="Joshanda", ingredients=("اصلُ السوس",), **SAFE)
    assert "P8" in reasons_for("Joshanda", case, library=[entry])


def test_the_verb_lead_is_not_the_metal():
    assert reasons_for("Good remedy", reason="Dryness can lead to cough", library=[GOOD]) == ""


@pytest.mark.parametrize("text_with_dose", ["5 g daily", "3-5 gm", "20 ml", "2 tablets", "10ml"])
def test_doses_from_the_llm_are_removed(text_with_dose):
    answer = answer_with(
        f"Good remedy {text_with_dose}", "Good remedy", diet_advice=[f"Honey {text_with_dose}"]
    )
    result, checks = check_prescription(make_case(), answer, [GOOD])
    assert len(result.remedies) == 1 and result.diet_advice == []
    assert "P1" in " ".join(checks.blocked[0].reasons)
    assert text_with_dose not in checks.model_dump_json()


def test_iron_is_flagged_but_allowed():
    entry = BookRemedy(name="Sharbat-i Fawlad", ingredients=(), **SAFE)
    result, checks = check_prescription(make_case(), answer_with("Sharbat-i Fawlād"), [entry])
    assert len(result.remedies) == 1
    assert "iron" in " ".join(checks.notes)


def test_database_from_phase_1_still_opens(tmp_path):
    url = f"sqlite:///{tmp_path}/old.db"
    with create_engine(url).begin() as connection:
        connection.execute(text(
            "CREATE TABLE cases (id INTEGER PRIMARY KEY, created_at VARCHAR(40), "
            "provider VARCHAR(20), model VARCHAR(200), 'case' JSON, result JSON)"
        ))
        connection.execute(text(
            "INSERT INTO cases VALUES (1, 'then', 'demo', 'm', '{}', :result)"
        ), {"result": DEMO_RESULT.model_dump_json()})
    from app.schemas import SavedCase

    old = SavedCase.model_validate(CaseStore(url).get(1), from_attributes=True)
    assert old.checks.blocked == []
