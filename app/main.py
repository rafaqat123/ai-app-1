"""The backend. Start it with: uvicorn app.main:app"""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, get_args

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse

from app.answer import answer_case
from app.config import ProviderName, Settings, get_settings
from app.db import CaseStore
from app.library import Library, SearchOff
from app.llm import LLMError, get_provider
from app.rules import find_urgent_signs, unanswered_questions, urgent_result
from app.schemas import BookPassage, CaseRequest, Checks, SavedCase
from app.signs import SIGNS

app = FastAPI(title="Unani Tibb clinical support (test version)")


@lru_cache
def get_store() -> CaseStore:
    return CaseStore(get_settings().database_url)


@lru_cache
def get_library() -> Library:
    s = get_settings()
    return Library(
        Path(s.books_folder), s.ollama_base_url, s.embedding_model, s.search_min_score
    )


SettingsDep = Annotated[Settings, Depends(get_settings)]
StoreDep = Annotated[CaseStore, Depends(get_store)]
LibraryDep = Annotated[Library, Depends(get_library)]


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
def create_case(
    request: CaseRequest, settings: SettingsDep, store: StoreDep, library: LibraryDep
) -> SavedCase:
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
            result, checks = answer_case(case, provider, settings, library)
        except LLMError as error:
            raise HTTPException(502, str(error)) from error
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


@app.get("/books")
def list_chapters(library: LibraryDep) -> list[dict]:
    return [
        {
            "book": c.passages[0].book, "title": c.title, "english": c.english,
            "pages": sorted({page for p in c.passages for page in p.pages}),
        }
        for c in library.chapters
    ]


@app.get("/books/search")
def search_books(q: str, library: LibraryDep) -> list[BookPassage]:
    try:
        return [passage for _, passage in library.search(q)]
    except SearchOff as error:
        raise HTTPException(503, str(error)) from error


@app.get("/books/{folder}/pages/{page}")
def read_page(folder: str, page: int, library: LibraryDep) -> FileResponse:
    path = library.page_picture(folder, page)
    if path is None:
        raise HTTPException(404, "There is no picture of this page.")
    return FileResponse(path)
