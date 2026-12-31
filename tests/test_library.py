import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app.config import Settings
from app.library import Library, SearchOff, read_chapter
from app.llm import DEMO_RESULT
from app.main import app, get_library
from tests.test_app import CASE, fake_llm, make_client  # noqa: F401

# Invented text, because the real book must stay out of this repository.
EYES = """title: آنکھ
english: Sore eyes
[10]
## علامات
eye signs here [11] and on the next page
## علاج
eye remedy with افیون
[12]
## غذا
eye diet
"""
COUGH = """title: کھانسی
english: Cough
scan: blurred
[20]
## اسباب
cough causes
"""


@pytest.fixture
def embedder():
    """Stands in for Ollama. A text about eyes gets one direction, a cough another."""
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            texts = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["input"]
            calls.append(texts)
            data = [
                {"object": "embedding", "index": i,
                 "embedding": [float("eye" in t), float("cough" in t.lower()), 0.1]}
                for i, t in enumerate(texts)
            ]
            usage = {"prompt_tokens": 1, "total_tokens": 1}
            body = json.dumps(
                {"object": "list", "data": data, "model": "m", "usage": usage}
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/v1", calls
    server.shutdown()


@pytest.fixture
def books(tmp_path):
    folder = tmp_path / "books" / "test"
    (folder / "text").mkdir(parents=True)
    (folder / "pages").mkdir()
    (folder / "book.json").write_text('{"name": "Test book", "checked": false}')
    (folder / "text" / "1.txt").write_text(EYES, encoding="utf-8")
    (folder / "text" / "2.txt").write_text(COUGH, encoding="utf-8")
    (folder / "pages" / "10.png").write_bytes(b"picture")
    (folder / "pages" / "99.png").write_bytes(b"not a loaded page")
    return folder.parent


@pytest.fixture
def client(make_client, books, embedder):  # noqa: F811
    def make(**settings):
        test_client = make_client(**settings)
        library = Library(books, embedder[0], "m", 0.5)
        app.dependency_overrides[get_library] = lambda: library
        return test_client

    return make


def test_pages_sections_and_risks():
    signs, treatment, diet = read_chapter(EYES, "Test book", "test", False).passages
    assert (signs.section, signs.pages) == ("signs", [10, 11])
    assert (treatment.pages, treatment.risky) == ([11], ["opium"])
    assert (diet.section, diet.pages, diet.risky) == ("diet", [12], [])
    assert signs.text == "eye signs here and on the next page"
    assert read_chapter(COUGH, "Test book", "test", False).passages[0].hard_to_read


def test_text_without_a_page_number_is_refused():
    with pytest.raises(ValueError, match="page number"):
        read_chapter("title: a\nenglish: b\n## غذا\nwords", "b", "b", False)


def test_vectors_are_kept_until_the_text_changes(books, embedder):
    url, calls = embedder
    Library(books, url, "m", 0.5).search("eye")
    Library(books, url, "m", 0.5).search("eye")
    assert [len(c) for c in calls] == [4, 1, 1]
    (books / "test" / "text" / "2.txt").write_text(COUGH + "more\n", encoding="utf-8")
    Library(books, url, "m", 0.5).search("eye")
    assert [len(c) for c in calls[3:]] == [5, 1]


def test_search_and_page_pictures(client):
    c = client()
    assert {p["english"] for p in c.get("/books/search", params={"q": "eye"}).json()} == {
        "Sore eyes"
    }
    assert c.get("/books/search", params={"q": "bicycle"}).json() == []
    assert c.get("/books/test/pages/10").content == b"picture"
    assert c.get("/books/test/pages/99").status_code == 404
    assert c.get("/books/..%2Ftest/pages/10").status_code == 404
    assert c.get("/books").json()[0]["pages"] == [10, 11, 12]


def answer(sources):
    result = DEMO_RESULT.model_copy(deep=True)
    result.diagnoses[0].sources = sources
    return 200, result.model_dump_json()


def post(c, provider):
    case = {**CASE, "main_complaint": "Itchy red eye"}
    body = {"case": case, "invented_case": True, "provider": provider}
    return c.post("/cases", json=body).json()


def test_local_llm_gets_passages_without_the_treatment(client, fake_llm):  # noqa: F811
    url, replies, requests = fake_llm
    replies.append(answer([1, 1, 2, 7]))
    saved = post(client(ollama_base_url=url), "ollama")
    sent = json.dumps(json.loads(requests[0]["messages"][1]["content"]))
    assert "eye signs here" in sent and "eye diet" in sent and "eye remedy" not in sent
    # 2 is the treatment, which it never saw, and 7 does not exist.
    assert saved["result"]["diagnoses"][0]["sources"] == [1]
    assert [p["section"] for p in saved["checks"]["passages"]] == ["signs", "treatment", "diet"]
    schema = requests[0]["response_format"]["json_schema"]["schema"]
    assert "sources" in schema["$defs"]["Diagnosis"]["required"]


@pytest.mark.parametrize("allowed", [False, True])
def test_cloud_llm_gets_book_text_only_if_allowed(
    client, fake_llm, monkeypatch, allowed  # noqa: F811
):
    from app import main
    from app.llm import Provider

    url, replies, requests = fake_llm
    replies.append(answer([1]))
    c = client(send_book_text_to_cloud=allowed)
    monkeypatch.setattr(main, "get_provider", lambda *_: Provider("groq", "m", url, "k", False))
    saved = post(c, "groq")
    assert ("eye signs here" in requests[0]["messages"][1]["content"]) == allowed
    assert saved["result"]["diagnoses"][0]["sources"] == ([1] if allowed else [])
    assert any("cloud LLM did not get" in n for n in saved["checks"]["notes"]) != allowed


def test_no_book_match_and_no_search(client, books, make_client):  # noqa: F811
    c = client()
    case = {**CASE, "main_complaint": "Tired"}
    body = {"case": case, "invented_case": True, "provider": "demo"}
    assert "No loaded chapter clearly" in c.post("/cases", json=body).json()["checks"]["notes"][0]

    broken = Library(books, "http://127.0.0.1:9/v1", "m", 0.5)
    app.dependency_overrides[get_library] = lambda: broken
    assert "Book search is off" in c.post("/cases", json=body).json()["checks"]["notes"][0]
    assert c.get("/books/search", params={"q": "eye"}).status_code == 503
    with pytest.raises(SearchOff):
        broken.search("eye")


def test_settings_default_keeps_books_local():
    assert Settings(_env_file=None).send_book_text_to_cloud is False


def test_a_vague_complaint_finds_no_chapter(books, monkeypatch):
    library = Library(books, "", "m", 0.5)
    eye, cough = library.passages[0], library.passages[-1]
    gum = eye.model_copy(update={"chapter": "gum"})
    found = [(0.60, eye), (0.59, cough), (0.58, gum)]
    monkeypatch.setattr(library, "search", lambda *_: found)
    assert library.for_case("unwell") == []
    found[2] = (0.52, gum)
    assert {p.english for p in library.for_case("sore eye")} == {"Sore eyes", "Cough"}
