# Unani Tibb clinical support (test version)

A practitioner enters a case. The app finds matching passages in the loaded books, asks an LLM for
possible diagnoses, applies fixed safety rules and saves the result.

**Use invented cases only.** Nothing here has been medically checked. Even with book passages, the
LLM can invent diagnoses and remedies that do not exist. Doses are left out on purpose.

## Safety rules

Fixed code, not the LLM, applies these rules:

1. **Before the LLM:** 12 urgent signs. If one applies, the LLM is not called and the app advises
   referral.
2. **After the LLM:** 9 prescription rules. Each blocked remedy is listed with the reason.

**The prescription is always empty for now.** Rule P2 blocks any remedy that a person has not checked
against a book page, and none is checked yet. The treatment passages are shown for reading only.

The rules are approved for testing with invented cases. A qualified clinician must approve them
before any real patient.

## Set up and start on Windows

You need Windows 10 (22H2) or newer, about 12 GB of memory and 15 GB of free disk space.

1. Install [Python](https://www.python.org/downloads) 3.11 or newer and
   [Ollama](https://ollama.com/download). Open Ollama once.
2. Get the code: `git clone https://github.com/rafaqat123/ai-app-1.git`, or `git pull` in the
   `ai-app-1` folder if you already have it.
3. Leave `haziq-books.zip` in your Downloads folder.
4. Double-click `setup.bat`. It installs the packages, unpacks the books, downloads two local models
   (about 6 GB) and makes the local LLM the default. If a download stops, run it again.
5. Double-click `start.bat`. The app opens in your browser. To stop it, close the two black windows.

After an update, run `setup.bat` again. In `.env` it changes only `LLM_PROVIDER` and `OLLAMA_MODEL`.

On Mac or Linux:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python setup_local.py
.venv/bin/python -m uvicorn app.main:app              # first window
.venv/bin/python -m streamlit run ui/streamlit_app.py # second window
```

To look around without any LLM, copy `.env.example` to `.env`. It starts in demo mode.

## Load the books

Books are private, so they are not in this repository. `setup.bat` unpacks `haziq-books.zip` from this
folder or from Downloads. To do it by hand, unzip it into the `ai-app-1` folder, so that
`books/haziq/book.json` exists, and run `ollama pull bge-m3` for the search model.

The **Books** tab searches in English or Urdu. A case shows the chapters that match it, each with the
page number and a picture of the page.

- The typed text came from scans and may contain mistakes. When an Urdu reader has checked it, set
  `checked` to `true` in `book.json`.
- The search always runs on your computer. Book text goes to a local LLM, but not to Gemini or Groq
  unless you set `SEND_BOOK_TEXT_TO_CLOUD=true`.
- The LLM never gets the treatment sections, because their doses are unchecked and some recipes
  contain opium or metals.
- To correct or add a chapter, edit the files in `books/haziq/text` and restart the backend.
  `app/library.py` describes the format.

## Switch between cloud and local

Set `LLM_PROVIDER` in `.env` and restart the backend. You can also pick a provider for a single
case on the form.

| Value | What it uses | What it needs |
| --- | --- | --- |
| `demo` | A fixed sample answer | Nothing |
| `gemini` | Google's free cloud API | `GEMINI_API_KEY` from [Google AI Studio](https://aistudio.google.com/apikey) |
| `groq` | Groq's free cloud API | `GROQ_API_KEY` from the [Groq console](https://console.groq.com/keys) |
| `ollama` | An LLM on your own computer | [Ollama](https://ollama.com/download), then `ollama pull gemma4:e2b` |

Set `OLLAMA_MODEL` in `.env` to change the local model. None needs a graphics card, but all are slow
without one. `gemma4:e2b` took about four minutes for a case on two fast processor cores, so an older
laptop may need ten or more. The first case is the slowest.

| Model | Download | Memory in the computer | Notes |
| --- | --- | --- | --- |
| `qwen3.5:2b` | 2.7 GB | About 8 GB | Fastest, invents more Unani terms |
| `gemma4:e2b` | 4.6 GB | About 12 GB | The default |
| `gemma4:12b` | 8 GB | About 16 GB | Not yet tested on the cases |

The cloud terms do not allow or advise clinical use, and Google may use free-tier text to improve
its products. Never send real patient details.

## Where things are

| File | Purpose |
| --- | --- |
| `setup_local.py` | Books, local models and `.env`, run by `setup.bat` |
| `app/config.py` | Settings, including the cloud or local switch |
| `app/schemas.py` | The fields of a case and of a result |
| `app/llm.py` | The prompt and the one function that calls every LLM |
| `app/answer.py` | The steps for one case: search, LLM, rules |
| `app/library.py` | Reading and searching the books |
| `app/signs.py` | The danger signs on the form |
| `app/rules.py` | The safety rules |
| `app/db.py` | Saving and reading cases (SQLite for now) |
| `app/main.py` | The backend addresses |
| `ui/streamlit_app.py` | The screens |
| `evals/cases.json` | The 20 approved test cases |
| `evals/search.json` | Questions that check the book search |

## Test

```powershell
.venv\Scripts\python -m pytest
```

The tests use a stand-in LLM server, so they need no key and no internet.

To run the 20 approved cases through the real LLM set in `.env`:

```powershell
.venv\Scripts\python -m evals.run
```

To check that questions find the right chapter:

```powershell
.venv\Scripts\python -m evals.search
```

## Keep out of this repository

This repository is public. Never commit `.env`, patient data or books. `.gitignore` already skips
`.env`, database files and the `books` and `data` folders.
