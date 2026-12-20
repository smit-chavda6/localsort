from pathlib import Path

import pytest

from localsort import start


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALSORT_HOME", str(tmp_path / ".localsort"))
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))  # used to expand "~"
    monkeypatch.setenv("USERPROFILE", str(tmp_path))  # the same, on Windows
    (tmp_path / "Pictures").mkdir()
    return tmp_path


def answers(*replies):
    it = iter(replies)
    return lambda prompt: next(it)


def test_first_run_with_defaults_saves_choices(home):
    said = []
    cfg = start.first_run(answers("", "", ""), said.append)
    assert cfg == {"sources": [str(home / "Pictures")],
                   "library": str(home / "Pictures" / "LocalSort"), "faces": False}
    assert start.load_config() == cfg
    assert (home / "Pictures" / "LocalSort").is_dir()
    assert any("never moved or changed" in s for s in said)


def test_first_run_asks_again_for_bad_answers(home):
    (home / "Phone").mkdir()
    said = []
    cfg = start.first_run(answers(
        str(home / "nope"),          # doesn't exist -> asked again
        str(home / "Phone"),
        str(home / "Phone"),         # same as the photos folder -> asked again
        str(home),                   # would contain the photos -> asked again
        "~/Sorted",                  # ~ is understood
        "y",
    ), said.append)
    assert cfg["sources"] == [str(home / "Phone")]
    assert cfg["library"] == str(home / "Sorted") and cfg["faces"] is True
    assert sum("Can't find" in s for s in said) == 1
    assert sum("inside the sorted folder" in s for s in said) == 2


def test_broken_config_means_asking_again(home):
    start.config_path().parent.mkdir(parents=True, exist_ok=True)
    start.config_path().write_text("{not json")
    assert start.load_config() is None
    start.config_path().write_text('{"sources": [], "library": "x"}')
    assert start.load_config() is None
