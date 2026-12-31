import zipfile

import pytest

import setup_local


def test_env_keeps_other_lines(tmp_path):
    (tmp_path / ".env").write_text("# note\nLLM_PROVIDER=demo\nGEMINI_API_KEY=secret\n")
    setup_local.write_env(tmp_path, "small:1b")
    assert (tmp_path / ".env").read_text() == (
        "# note\nLLM_PROVIDER=ollama\nGEMINI_API_KEY=secret\nOLLAMA_MODEL=small:1b\n"
    )


def test_env_is_made_from_the_example(tmp_path):
    (tmp_path / ".env.example").write_text("LLM_PROVIDER=demo\nOLLAMA_MODEL=big\n")
    setup_local.write_env(tmp_path, "small:1b")
    assert (tmp_path / ".env").read_text() == "LLM_PROVIDER=ollama\nOLLAMA_MODEL=small:1b\n"


def test_books_are_unpacked(tmp_path):
    app, downloads = tmp_path / "app", tmp_path / "downloads"
    app.mkdir()
    downloads.mkdir()
    assert not setup_local.unpack_books(app, [app, downloads])
    with zipfile.ZipFile(downloads / setup_local.BOOKS, "w") as z:
        z.writestr("books/haziq/book.json", "{}")
    assert setup_local.unpack_books(app, [app, downloads])
    assert (app / "books" / "haziq" / "book.json").is_file()


@pytest.mark.parametrize("name", ["other.txt", "books/../../evil.txt"])
def test_a_wrong_package_is_refused(tmp_path, name):
    with zipfile.ZipFile(tmp_path / setup_local.BOOKS, "w") as z:
        z.writestr(name, "x")
    with pytest.raises(SystemExit):
        setup_local.unpack_books(tmp_path, [tmp_path])
