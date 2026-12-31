# Unani Tibb clinical support (test version)

A practitioner enters a case and gets possible diagnoses and remedy suggestions from an LLM.
It makes one LLM call, applies fixed safety rules and saves the result.

**Use invented cases only.** Nothing here has been medically checked. The answers come from the
LLM's general knowledge, not from your books, so it can invent diagnoses and remedies that do not
exist. Doses are left out on purpose.

## Safety rules

Fixed code, not the LLM, applies these rules:

1. **Before the LLM:** 12 urgent signs. If one applies, the LLM is not called and the app advises
   referral.
2. **After the LLM:** 9 prescription rules. Each blocked remedy is listed with the reason.

**The prescription is always empty for now.** Rule P2 blocks any remedy that is not in the books, and
no book is loaded yet.

The rules are approved for testing with invented cases. A qualified clinician must approve them
before any real patient.

## Set up (Windows PowerShell)

You need Python 3.11 or newer.

```powershell
git clone https://github.com/rafaqat123/ai-app-1.git
cd ai-app-1
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env
```

On Mac or Linux, use `python3 -m venv .venv`, `.venv/bin/python` and `cp`.

## Run

Use two PowerShell windows, both in the `ai-app-1` folder:

```powershell
.venv\Scripts\python -m uvicorn app.main:app
```

```powershell
.venv\Scripts\python -m streamlit run ui/streamlit_app.py
```

Streamlit opens the app in your browser. It starts in demo mode, which needs no key.

## Switch between cloud and local

Set `LLM_PROVIDER` in `.env` and restart the backend. You can also pick a provider for a single
case on the form.

| Value | What it uses | What it needs |
| --- | --- | --- |
| `demo` | A fixed sample answer | Nothing |
| `gemini` | Google's free cloud API | `GEMINI_API_KEY` from [Google AI Studio](https://aistudio.google.com/apikey) |
| `groq` | Groq's free cloud API | `GROQ_API_KEY` from the [Groq console](https://console.groq.com/keys) |
| `ollama` | An LLM on your own computer | [Ollama](https://ollama.com/download), then `ollama pull gemma4:12b` |

`gemma4:12b` is about an 8 GB download and wants about 16 GB of memory. On a smaller computer, try
`ollama pull qwen3.5:4b` and set `OLLAMA_MODEL=qwen3.5:4b`. Without a graphics card, expect a few
minutes for each case.

The cloud terms do not allow or advise clinical use, and Google may use free-tier text to improve
its products. Never send real patient details.

## Where things are

| File | Purpose |
| --- | --- |
| `app/config.py` | Settings, including the cloud or local switch |
| `app/schemas.py` | The fields of a case and of a result |
| `app/llm.py` | The prompt and the one function that calls every LLM |
| `app/signs.py` | The danger signs on the form |
| `app/rules.py` | The safety rules |
| `app/db.py` | Saving and reading cases (SQLite for now) |
| `app/main.py` | The backend addresses |
| `ui/streamlit_app.py` | The screens |
| `evals/cases.json` | The 20 approved test cases |

## Test

```powershell
.venv\Scripts\python -m pytest
```

The tests use a stand-in LLM server, so they need no key and no internet.

To run the 20 approved cases through the real LLM set in `.env`:

```powershell
.venv\Scripts\python -m evals.run
```

## Keep out of this repository

This repository is public. Never commit `.env`, patient data or books. `.gitignore` already skips
`.env`, database files and the `books` and `data` folders.
