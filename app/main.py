"""The backend. Start it with: uvicorn app.main:app"""

from functools import lru_cache
from typing import Annotated, get_args

from fastapi import Depends, FastAPI, HTTPException

from app.config import ProviderName, Settings, get_settings
from app.db import CaseStore
from app.llm import LLMError, analyse_case, get_provider
from app.rules import check_prescription, find_urgent_signs, unanswered_questions, urgent_result
from app.schemas import CaseRequest, Checks, SavedCase
from app.signs import SIGNS

app = FastAPI(title="Unani Tibb clinical support (test version)")


@lru_cache
def get_store() -> CaseStore:
    return CaseStore(get_settings().database_url)


SettingsDep = Annotated[Settings, Depends(get_settings)]
StoreDep = Annotated[CaseStore, Depends(get_store)]


@app.get("/providers")
def list_providers(settings: SettingsDep):
    providers = [get_provider(settings, name) for name in get_args(ProviderName)]
    return {
        "default": settings.llm_provider,
        "providers": [
            {"name": p.name, "model": p.model, "local": p.is_local, "ready": p.ready}
            for p in providers
        ],
    }


@app.get("/danger-signs")
def list_danger_signs() -> dict[str, str]:
    return SIGNS


@app.post("/cases", status_code=201)
def create_case(request: CaseRequest, settings: SettingsDep, store: StoreDep) -> SavedCase:
    provider = get_provider(settings, request.provider)
    case = request.case
    model = provider.model
    urgent = find_urgent_signs(case)
    if urgent:
        # The LLM is not called at all, so it cannot talk anyone out of a referral.
        result, checks, model = urgent_result(urgent), Checks(urgent=urgent), "not called"
    else:
        questions = unanswered_questions(case)
        if questions:
            raise HTTPException(422, "P3: " + " ".join(questions))
        try:
            answer = analyse_case(case, provider, settings.llm_timeout_seconds)
        except LLMError as error:
            raise HTTPException(502, str(error)) from error
        result, checks = check_prescription(case, answer)
    row = store.save(
        provider.name, model, case.model_dump(), result.model_dump(), checks.model_dump()
    )
    return SavedCase.model_validate(row, from_attributes=True)


@app.get("/cases")
def list_cases(store: StoreDep) -> list[SavedCase]:
    return [SavedCase.model_validate(row, from_attributes=True) for row in store.latest()]


@app.get("/cases/{case_id}")
def read_case(case_id: int, store: StoreDep) -> SavedCase:
    row = store.get(case_id)
    if row is None:
        raise HTTPException(404, "No case has this number.")
    return SavedCase.model_validate(row, from_attributes=True)
