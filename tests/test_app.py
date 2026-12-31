import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.db import CaseStore
from app.llm import DEMO_RESULT, get_provider
from app.library import Library
from app.main import app, get_library, get_store

CASE = {
    "age_years": 34, "sex": "female", "weight_kg": 62, "pregnancy": "no",
    "pulse_bpm": 78, "temperature_c": 36.9, "systolic": 118, "diastolic": 76,
    "main_complaint": "Itchy red eyes", "duration": "3 days", "danger_signs": [],
    "allergies": "none", "current_medicines": "none", "kidney_or_liver_disease": "none",
}
GOOD = DEMO_RESULT.model_dump_json()


@pytest.fixture
def fake_llm():
    """A small web server that speaks the same protocol as Gemini, Groq and Ollama."""
    replies, requests = [], []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            status, text = replies.pop(0)
            message = {"role": "assistant", "content": text}
            body = json.dumps({
                "id": "1", "object": "chat.completion", "created": 0, "model": "m",
                "choices": [{"index": 0, "finish_reason": "stop", "message": message}],
            }).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/v1", replies, requests
    server.shutdown()


@pytest.fixture
def make_client(tmp_path):
    def make(**settings):
        store = CaseStore(f"sqlite:///{tmp_path}/test.db")
        app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, **settings)
        app.dependency_overrides[get_store] = lambda: store
        no_books = Library(tmp_path / "none", "", "", 0.5)
        app.dependency_overrides[get_library] = lambda: no_books
        return TestClient(app)

    yield make
    app.dependency_overrides.clear()


def post(client, case=CASE, **extra):
    return client.post("/cases", json={"case": case, "invented_case": True, **extra})


def test_case_is_saved_and_can_be_read_back(make_client):
    client = make_client(llm_provider="demo")
    created = post(client)
    assert created.status_code == 201
    assert client.get(f"/cases/{created.json()['id']}").json() == created.json()
    assert len(client.get("/cases").json()) == 1
    assert client.get("/cases/999").status_code == 404


def test_setting_and_request_both_switch_the_provider(make_client, fake_llm):
    url, replies, requests = fake_llm
    replies.append((200, GOOD))
    client = make_client(llm_provider="ollama", ollama_base_url=url, ollama_model="local-model")
    assert post(client).json()["provider"] == "ollama"
    assert requests[0]["model"] == "local-model"
    assert requests[0]["response_format"]["json_schema"]["strict"] is True
    assert requests[0]["reasoning_effort"] == "none"
    assert post(client, provider="demo").json()["provider"] == "demo"
    assert len(requests) == 1


def test_cloud_and_local_are_told_apart():
    settings = Settings(_env_file=None)
    assert [get_provider(settings, n).is_local for n in ("gemini", "groq", "ollama")] == [
        False, False, True,
    ]


def test_wrong_shape_is_corrected_once(make_client, fake_llm):
    url, replies, requests = fake_llm
    replies += [(200, '{"diagnoses": []}'), (200, GOOD)]
    client = make_client(llm_provider="ollama", ollama_base_url=url)
    assert post(client).status_code == 201
    assert "remedies" in requests[1]["messages"][-1]["content"]


def test_unusable_answer_is_not_saved(make_client, fake_llm):
    url, replies, _ = fake_llm
    replies += [(200, "sorry"), (200, "sorry")]
    client = make_client(llm_provider="ollama", ollama_base_url=url)
    assert post(client).status_code == 502
    assert client.get("/cases").json() == []


def test_missing_model_says_how_to_get_it(make_client, fake_llm):
    url, replies, _ = fake_llm
    replies.append((404, ""))
    client = make_client(llm_provider="ollama", ollama_base_url=url)
    assert "ollama pull gemma4:12b" in post(client).json()["detail"]


def test_missing_key_is_explained(make_client):
    response = post(make_client(llm_provider="gemini"))
    assert response.status_code == 502
    assert "GEMINI_API_KEY" in response.json()["detail"]


@pytest.mark.parametrize("change", [
    {"systolic": 70, "diastolic": 90},
    {"temperature_c": 98.6},
    {"allergies": ""},
    {"pulse_bpm": None},
])
def test_bad_input_is_refused(make_client, change):
    assert post(make_client(), case={**CASE, **change}).status_code == 422


def test_real_patients_are_refused(make_client):
    body = {"case": CASE, "invented_case": False}
    assert make_client().post("/cases", json=body).status_code == 422


def test_result_schema_is_strict():
    from app.schemas import CaseResult

    schema = CaseResult.model_json_schema(mode="serialization")
    for part in [schema, *schema["$defs"].values()]:
        assert part["additionalProperties"] is False
        assert set(part["required"]) == set(part["properties"])
