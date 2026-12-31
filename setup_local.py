"""Set up the local LLM and the books. setup.bat runs this, or: python setup_local.py

It is safe to run again. In .env it changes only LLM_PROVIDER and OLLAMA_MODEL.
"""

import json
import shutil
import sys
import zipfile
from pathlib import Path

import httpx

from app.config import Settings

HERE = Path(__file__).parent
BOOKS = "haziq-books.zip"


def set_values(text: str, values: dict[str, str]) -> str:
    """Change or add NAME=value lines and leave every other line alone."""
    lines = text.splitlines()
    for name, value in values.items():
        new = f"{name}={value}"
        places = [i for i, line in enumerate(lines) if line.startswith(f"{name}=")]
        for i in places:
            lines[i] = new
        if not places:
            lines.append(new)
    return "\n".join(lines) + "\n"


def write_env(folder: Path, model: str):
    env = folder / ".env"
    if not env.exists():
        shutil.copy(folder / ".env.example", env)
    text = env.read_text(encoding="utf-8")
    env.write_text(
        set_values(text, {"LLM_PROVIDER": "ollama", "OLLAMA_MODEL": model}), encoding="utf-8"
    )


def unpack_books(folder: Path, places: list[Path]) -> bool:
    """Unzip the private book package if it is in one of these places."""
    package = next((p / BOOKS for p in places if (p / BOOKS).is_file()), None)
    if package is None:
        return (folder / "books").is_dir()
    with zipfile.ZipFile(package) as archive:
        if any(not name.startswith("books/") or ".." in name for name in archive.namelist()):
            sys.exit(f"{package} is not a book package.")
        archive.extractall(folder)
    return True


def pull(address: str, model: str):
    """Download a model, or do nothing if it is already here."""
    print(f"Getting {model} ...", flush=True)
    last = ""
    with httpx.stream("POST", f"{address}/api/pull", json={"model": model}, timeout=600) as reply:
        reply.raise_for_status()
        for line in filter(None, reply.iter_lines()):
            step = json.loads(line)
            if "error" in step:
                sys.exit(f"Could not get {model}: {step['error']}. Run this again to continue.")
            if step.get("total"):
                shown = f"  {100 * step.get('completed', 0) // step['total']}%"
                if shown != last:
                    print(shown, end="\r", flush=True)
                    last = shown
    print("  ready")


def main():
    # The model in the code is the one chosen for a computer without a graphics card.
    settings = Settings(_env_file=None)
    address = settings.ollama_base_url.removesuffix("/v1")
    try:
        httpx.get(f"{address}/api/version", timeout=10).raise_for_status()
    except httpx.HTTPError:
        sys.exit("Ollama is not running. Install it from https://ollama.com/download, "
                 "open it once, then run this again.")
    if unpack_books(HERE, [HERE, Path.home() / "Downloads"]):
        print("Books: found.")
    else:
        print(f"Books: none. Put {BOOKS} in this folder or in Downloads and run this again.")
    try:
        for model in (settings.embedding_model, settings.ollama_model):
            pull(address, model)
    except httpx.HTTPError as error:
        sys.exit(f"The download stopped ({error}). Run this again to continue.")
    write_env(HERE, settings.ollama_model)
    print("Done. The app now uses the local LLM. Start it with start.bat.")


if __name__ == "__main__":
    main()
