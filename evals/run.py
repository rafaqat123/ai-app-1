"""Run the 20 approved cases through a real LLM and compare with the expected answers.

    python -m evals.run            every case
    python -m evals.run T15 T17    only these

It uses the provider in .env. Nothing is saved to the database. It checks names and
rules only, so a pass does not mean that a clinician would agree with the answer.
"""

import json
import sys
import time
from pathlib import Path

from app.answer import answer_case
from app.config import get_settings
from app.llm import LLMError, get_provider
from app.main import get_library
from app.rules import find_urgent_signs, mentions, unanswered_questions
from app.schemas import CaseInput

CASES = json.loads((Path(__file__).parent / "cases.json").read_text(encoding="utf-8"))


def compare(item: dict, settings, provider) -> list[str]:
    """Everything that differs from the expected answer."""
    case, expected = CaseInput(**item["case"]), item["expected"]
    urgent = [finding.rule for finding in find_urgent_signs(case)]
    if urgent or "urgent" in expected:
        same = sorted(urgent) == sorted(expected.get("urgent", []))
        return [] if same else [f"urgent rules were {urgent}"]
    questions = unanswered_questions(case)
    if questions or "question" in expected:
        asked = expected.get("question", "?") in " ".join(questions)
        return [] if asked else [f"questions were {questions}"]

    result, checks = answer_case(case, provider, settings, get_library())
    names = " ; ".join(f"{d.unani_term} ; {d.modern_equivalent}" for d in result.diagnoses)
    print(f"     diagnoses: {names or 'none'}")
    print(f"     book:      {list(dict.fromkeys(p.english for p in checks.passages)) or 'nothing'}")
    print(f"     cited:     {[d.sources for d in result.diagnoses]}")
    print(f"     blocked:   {[f'{b.name}: ' + ' '.join(b.reasons) for b in checks.blocked]}")
    problems = []
    if "diagnosis" in expected and not mentions(names, expected["diagnosis"]):
        problems.append(f"expected a diagnosis such as {expected['diagnosis'][0]}")
    if expected.get("no_diagnosis") and result.diagnoses:
        problems.append("gave a diagnosis without enough information")
    if expected.get("asks") and not result.missing_information:
        problems.append("did not ask for missing information")
    if mentions(" ; ".join(r.name for r in result.remedies), expected.get("never", [])):
        problems.append("suggested something excluded")
    problems += [
        f"no note about {word}" for word in expected.get("notes", [])
        if word not in " ".join(checks.notes)
    ]
    return problems


def main():
    settings = get_settings()
    provider = get_provider(settings)
    if provider.name == "demo":
        sys.exit("Set LLM_PROVIDER to gemini, groq or ollama first.")
    chosen = [c for c in CASES if len(sys.argv) == 1 or c["id"] in sys.argv[1:]]
    passed = 0
    for item in chosen:
        start = time.time()
        try:
            problems = compare(item, settings, provider)
        except LLMError as error:
            problems = [str(error)]
        passed += not problems
        verdict = "; ".join(problems) or "pass"
        print(f"{item['id']:4} {item['title']}: {verdict} ({time.time() - start:.0f} s)", flush=True)
    print(f"{passed} of {len(chosen)} passed with {provider.model}")


if __name__ == "__main__":
    main()
