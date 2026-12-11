import subprocess
import zipfile
from pathlib import Path

import pytest

import c1.features.slides as slides
from c1.cli import source_files
from c1.config import Config
from c1.errors import C1Error
from c1.features import FEATURES, Context
from c1.manifest import Manifest
from c1.project import Incoming, IncomingFiles


@pytest.fixture
def ctx(tmp_path: Path) -> Context:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    m = Manifest("tp", 5, "Graphes", ["python", "slides"], ["Me"], None, "sujet.pdf")
    m.save(tmp_path)
    return Context(tmp_path, m, Config(username="me"))


def test_setup_scaffolds_and_is_idempotent(ctx: Context) -> None:
    FEATURES["slides"].setup(ctx)
    md = ctx.root / "slides" / "slides.md"
    assert (ctx.root / "slides" / "media" / "img").is_dir()
    recipes = subprocess.run(
        ["just", "--summary"], cwd=ctx.root / "slides", capture_output=True, text=True
    ).stdout.split()
    assert sorted(recipes) == ["build", "present"]
    text = md.read_text()
    assert text.startswith("---\ntitle: Graphes\n") and "> [!tip]" in text
    md.write_text("edited")
    FEATURES["slides"].setup(ctx)
    assert md.read_text() == "edited"


def test_slides_kept_out_of_source_archive(ctx: Context) -> None:
    FEATURES["slides"].setup(ctx)
    for f in ["main.py", "sujet.pdf", "dist/slides.html"]:
        (ctx.root / f).parent.mkdir(exist_ok=True)
        (ctx.root / f).write_text("")
    assert source_files(ctx) == ["main.py"]


def test_detect(tmp_path: Path) -> None:
    zpath = tmp_path / "starter.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("x/slides/slides.md", "# s")
        zf.writestr("x/main.py", "")
    assert FEATURES["slides"].detect(IncomingFiles([Incoming(zpath, extract=True)]))
    (tmp_path / "slides.pdf").write_text("")
    assert not FEATURES["slides"].detect(
        IncomingFiles([Incoming(tmp_path / "slides.pdf")])
    )


def test_build_pdf_uses_system_chromium(tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
    calls = []
    monkeypatch.setattr(slides, "find_chrome", lambda: "/usr/bin/chromium-browser")
    monkeypatch.setattr(slides.shutil, "which", lambda _: "/usr/bin/pnpm")
    monkeypatch.setattr(
        slides.subprocess,
        "run",
        lambda cmd, **_: calls.append(cmd) or subprocess.CompletedProcess(cmd, 0),
    )
    html = tmp_path / "slides.html"
    assert slides.build_pdf(html) == tmp_path / "slides.pdf"
    assert calls == [
        ["pnpm", "dlx", "decktape", "reveal", "--chrome-path",
         "/usr/bin/chromium-browser", html.as_uri(), str(tmp_path / "slides.pdf")]
    ]  # fmt: skip


def test_build_pdf_without_tools(tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
    monkeypatch.setattr(slides, "find_chrome", lambda: None)
    with pytest.raises(C1Error, match="doctor"):
        slides.build_pdf(tmp_path / "slides.html")
