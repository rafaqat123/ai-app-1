"""Check that questions find the right chapter: python -m evals.search

Each line of search.json is a question and a word from the expected chapter title,
or null if no loaded chapter fits. Needs the books and Ollama.
"""

import json
from pathlib import Path

from app.main import get_library


def main():
    library = get_library()
    questions = json.loads((Path(__file__).parent / "search.json").read_text(encoding="utf-8"))
    passed = 0
    for question, expected in questions:
        found = list(dict.fromkeys(p.english for p in library.for_case(question)))
        good = any(expected in title.lower() for title in found) if expected else not found
        passed += good
        print(f"{'pass' if good else 'FAIL'}  {question}  ->  {found or 'nothing'}")
    print(f"{passed} of {len(questions)} passed")


if __name__ == "__main__":
    main()
