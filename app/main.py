"""The backend. Start it with: uvicorn app.main:app"""

from functools import lru_cache
from typing import Annotated, get_args

from fastapi import Depends, FastAPI, HTTPException

from app.config import ProviderName, Settings, get_settings
from app.db import CaseStore
from app.llm import LLMError, analyse_case, get_provider
from app.schemas import CaseRequest, SavedCase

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


@app.post("/cases", status_code=201)
def create_case(request: CaseRequest, settings: SettingsDep, store: StoreDep) -> SavedCase:
    provider = get_provider(settings, request.provider)
    try:
        result = analyse_case(request.case, provider, settings.llm_timeout_seconds)
    except LLMError as error:
        raise HTTPException(502, str(error)) from error
    row = store.save(
        provider.name, provider.model, request.case.model_dump(), result.model_dump()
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
