"""One case from start to finish: find passages, ask the LLM, apply the rules."""

from app.config import Settings
from app.library import FOR_LLM, Library, SearchOff
from app.llm import Provider, analyse_case
from app.rules import check_prescription
from app.schemas import CaseInput, CaseResult, Checks


def answer_case(
    case: CaseInput, provider: Provider, settings: Settings, library: Library
) -> tuple[CaseResult, Checks]:
    passages, notes = [], []
    try:
        passages = library.for_case(
            ". ".join(filter(None, [case.main_complaint, case.other_symptoms]))
        )
        if not passages:
            notes.append(
                "No loaded chapter clearly matches this case, so the answer is not from a book. "
                "More symptoms may help."
            )
    except SearchOff as error:
        notes.append(f"{error} The answer is not from a book.")

    to_llm = {n: p for n, p in enumerate(passages, 1) if p.section in FOR_LLM}
    if to_llm and not (provider.is_local or settings.send_book_text_to_cloud):
        to_llm = {}
        notes.append("The cloud LLM did not get the book text, so its answer is its own.")

    # A copy, because the demo answer is one shared object.
    answer = analyse_case(case, provider, settings.llm_timeout_seconds, to_llm).model_copy(
        deep=True
    )
    for diagnosis in answer.diagnoses:
        # The LLM can only cite passages that it was given.
        diagnosis.sources = [n for n in dict.fromkeys(diagnosis.sources) if n in to_llm]
    result, checks = check_prescription(case, answer)
    checks.passages, checks.notes = passages, notes + checks.notes
    return result, checks
