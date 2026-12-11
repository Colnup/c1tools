import subprocess
from pathlib import Path

import pytest

from c1 import prompts
from c1.config import Config
from c1.features import FEATURES, Context
from c1.features.java import main_class
from c1.manifest import Manifest
from c1.project import Incoming, IncomingFiles
from c1.remote import setup_remote


def preselected(tmp_path: Path, *names: str) -> list[str]:
    items = []
    for name in names:
        (tmp_path / name).write_text("")
        items.append(Incoming(tmp_path / name))
    files = IncomingFiles(items)
    return [n for n, f in FEATURES.items() if f.detect(files)]


def test_detection_per_stack(tmp_path: Path) -> None:
    assert preselected(tmp_path, "Main.java") == ["java", "report"]
    assert preselected(tmp_path, "pom.xml") == ["java", "report"]
    assert preselected(tmp_path, "tp.c", "Makefile") == ["code", "report"]
    assert preselected(tmp_path, "main.rs", "app.ts") == ["js", "code", "report"]
    assert preselected(tmp_path, "sujet.pdf") == ["report"]


def test_main_class(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "A.java").write_text("class A {}")
    assert main_class(tmp_path) == tmp_path / "src" / "A.java"
    (tmp_path / "src" / "B.java").write_text(
        "public class B {\n  public static void main (String[] args) {}\n}"
    )
    assert main_class(tmp_path) == tmp_path / "src" / "B.java"


@pytest.fixture
def ctx(tmp_path: Path) -> Context:
    root = tmp_path / "01_ALGO" / "tp02"
    root.mkdir(parents=True)
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    m = Manifest("tp", 2, "T", ["code"], ["Me"])
    return Context(root, m, Config(git_remote_base="git@gitea.example.org:me/"))


def origin(root: Path) -> str:
    return subprocess.run(
        ["git", "remote", "get-url", "origin"], cwd=root, capture_output=True, text=True
    ).stdout.strip()


def test_remote_defaults_to_none(ctx: Context, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(prompts, "ASSUME_YES", True)
    setup_remote(ctx)
    assert origin(ctx.root) == ""


def test_remote_added_once(ctx: Context, monkeypatch: pytest.MonkeyPatch) -> None:
    asked = []
    monkeypatch.setattr(prompts, "confirm", lambda *a, **k: asked.append(a) or True)
    monkeypatch.setattr(prompts, "text", lambda msg, default="": default)
    setup_remote(ctx)
    setup_remote(ctx)
    assert origin(ctx.root) == "git@gitea.example.org:me/01-algo-tp02.git"
    assert len(asked) == 1
