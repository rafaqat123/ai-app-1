"""Search in the books.

Book text never goes into git. Each book is a folder:

    books/haziq/book.json     {"name": "Haziq", "checked": false}
    books/haziq/text/*.txt    one chapter in each file, see read_chapter
    books/haziq/pages/61.png  a picture of each printed page

The search compares meanings, not letters, so an English question finds an Urdu
passage. The embedding model that does this always runs locally, through Ollama.
"""

import hashlib
import json
import re
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

import numpy as np
from openai import OpenAI, OpenAIError

from app.rules import NEVER, mentions
from app.schemas import BookPassage

SECTIONS = {
    "تعارف": "introduction", "اسباب": "causes", "علامات": "signs", "علاج": "treatment",
    "پرہیز": "avoid", "غذا": "diet", "نوٹ": "note",
}
# The LLM does not get the treatment section: its doses are unchecked, and some
# recipes contain opium or metals. The practitioner sees it beside the page picture.
FOR_LLM = ("causes", "signs", "avoid", "diet", "note")

# Risky things in the books that rule P9 does not name.
ALSO_RISKY = {
    "دھتورہ": "datura", "بزرالبنج": "henbane", "قنب": "cannabis", "فرفیون": "euphorbium",
    "آکھ": "calotropis", "سقمونیا": "scammony", "جونکیں": "leeches",
}

PAGE = re.compile(r"\s*\[(\d+)\]\s*")


class SearchOff(Exception):
    """The search cannot run. The text says what to do."""


@dataclass
class Chapter:
    title: str
    english: str
    passages: list[BookPassage] = field(default_factory=list)


def read_chapter(text: str, book: str, folder: str, checked: bool) -> Chapter:
    """Read one chapter file.

    It starts with "title:", "english:" and, if known, "roman:" lines. After that "## " starts a section,
    [61] marks where printed page 61 begins, and every other line is one passage.
    """
    info: dict[str, str] = {}
    chapter = None
    section, page = "introduction", 0
    for line in filter(None, map(str.strip, text.splitlines())):
        if chapter is None and ": " in line and not line.startswith("["):
            key, value = line.split(": ", 1)
            info[key] = value
            continue
        if chapter is None:
            chapter = Chapter(info["title"], info["english"])
        if line.startswith("## "):
            section = SECTIONS[line[3:]]
            continue
        marks = [int(number) for number in PAGE.findall(line)]
        words = PAGE.sub(" ", line).strip()
        if words:
            if not page and not PAGE.match(line):
                raise ValueError(f"{info['title']}: text before the first page number")
            pages = marks if PAGE.match(line) else [page, *marks]
            risky = {NEVER[t] for t in mentions(words, NEVER)}
            risky |= {ALSO_RISKY[t] for t in mentions(words, ALSO_RISKY)}
            chapter.passages.append(BookPassage(
                book=book, folder=folder, chapter=chapter.title, english=chapter.english,
                roman=info.get("roman", ""),
                section=section, pages=pages, text=words, checked=checked,
                hard_to_read="scan" in info, risky=sorted(risky),
            ))
        if marks:
            page = marks[-1]
    if chapter is None:
        raise ValueError("The chapter file has no text.")
    return chapter


class Library:
    def __init__(self, folder: Path, base_url: str, model: str, min_score: float):
        self.folder, self.base_url, self.model = folder, base_url, model
        self.min_score = min_score

    @cached_property
    def chapters(self) -> list[Chapter]:
        chapters = []
        for info in sorted(self.folder.glob("*/book.json")):
            book = json.loads(info.read_text(encoding="utf-8"))
            for file in sorted((info.parent / "text").glob("*.txt")):
                chapters.append(read_chapter(
                    file.read_text(encoding="utf-8"), book["name"], info.parent.name,
                    book["checked"],
                ))
        return chapters

    @cached_property
    def passages(self) -> list[BookPassage]:
        return [passage for chapter in self.chapters for passage in chapter.passages]

    def page_picture(self, folder: str, page: int) -> Path | None:
        known = any(folder == p.folder and page in p.pages for p in self.passages)
        path = self.folder / folder / "pages" / f"{page}.png"
        return path if known and path.is_file() else None

    def _embed(self, texts: list[str]) -> np.ndarray:
        client = OpenAI(base_url=self.base_url, api_key="ollama", timeout=600, max_retries=0)
        vectors = []
        try:
            for start in range(0, len(texts), 16):
                reply = client.embeddings.create(model=self.model, input=texts[start:start + 16])
                vectors += [item.embedding for item in reply.data]
        except OpenAIError as error:
            raise SearchOff(
                f"Book search is off. Start Ollama and run: ollama pull {self.model}"
            ) from error
        array = np.array(vectors, dtype=np.float32)
        return array / np.linalg.norm(array, axis=1, keepdims=True)

    @cached_property
    def _vectors(self) -> np.ndarray:
        """One vector for each passage, kept on disk until the text or the model changes."""
        texts = [f"{p.chapter}. {p.english}. {p.section}. {p.text}" for p in self.passages]
        key = hashlib.sha256("\n".join([self.model, *texts]).encode()).hexdigest()
        file = self.folder / "vectors.npz"
        if file.is_file():
            with np.load(file) as saved:
                if str(saved["key"]) == key:
                    return saved["vectors"]
        vectors = self._embed(texts)
        np.savez(file, key=key, vectors=vectors)
        return vectors

    def search(self, question: str, limit: int = 5) -> list[tuple[float, BookPassage]]:
        """The closest passages, best first. Empty if nothing is close enough."""
        if not self.passages:
            return []
        scores = self._vectors @ self._embed([question])[0]
        best = np.argsort(-scores)[:limit]
        return [(float(scores[i]), self.passages[i]) for i in best if scores[i] >= self.min_score]

    def for_case(self, complaint: str, limit: int = 2) -> list[BookPassage]:
        """All passages of the best chapters, so signs, treatment and parhez stay together."""
        found = self.search(complaint, 40)
        close = {p.chapter for score, p in found if score > found[0][0] - 0.03}
        if len(close) > 2:
            return []  # "Feels unwell" fits every chapter a little and none well.
        # A second chapter counts only if it fits almost as well as the first.
        titles = [p.chapter for score, p in found if score > found[0][0] - 0.05]
        titles = list(dict.fromkeys(titles))[:limit]
        return [p for title in titles for p in self.passages if p.chapter == title]
