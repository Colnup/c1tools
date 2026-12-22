import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest
import yaml

from c1.archive import has_code, make_zip, project_files
from c1.config import Config, load_config
from c1.errors import C1Error
from c1.features import Context
from c1.manifest import Manifest
from c1.project import (
    INDEX_BEGIN,
    Incoming,
    gather,
    next_index,
    recent_downloads,
    slugify,
    update_lesson_index,
)

DATA = Path(__file__).parents[1] / "src" / "c1" / "data"


def test_slugify() -> None:
    assert slugify("Projet 02 — Énoncé (v2)") == "projet_02_enonce_v2"
    assert slugify("???") == "untitled"


def test_next_index_any_prefix_length(tmp_path: Path) -> None:
    for d in ["tp01", "TP03", "tp03-old", "exam02", "td07"]:
        (tmp_path / d).mkdir()
    assert next_index(tmp_path, "tp") == 4
    assert next_index(tmp_path, "exam") == 3
    assert next_index(tmp_path, "cm") == 1


def test_recent_downloads_skips_partial_and_old(tmp_path: Path) -> None:
    (tmp_path / "a.pdf").write_text("x")
    (tmp_path / "b.pdf.part").write_text("x")
    (tmp_path / ".hidden").write_text("x")
    old = tmp_path / "old.pdf"
    old.write_text("x")
    os.utime(old, (time.time() - 3 * 86400,) * 2)
    assert [f.name for f in recent_downloads(tmp_path)] == ["a.pdf"]


def test_gather_flattens_single_top_folder_zip(tmp_path: Path) -> None:
    dl, dest = tmp_path / "dl", tmp_path / "proj"
    dl.mkdir(), dest.mkdir()
    zpath = dl / "starter.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("starter/main.py", "print()")
        zf.writestr("starter/sujet.pdf", "%PDF")
        zf.writestr("__MACOSX/starter/._main.py", "")
    item = Incoming(zpath, extract=True)
    assert sorted(item.resulting_names()) == ["main.py", "sujet.pdf"]
    gather([item], dest)
    assert sorted(p.name for p in dest.iterdir()) == ["main.py", "sujet.pdf"]
    assert not zpath.exists()


def test_lesson_index_is_idempotent_and_keeps_user_text(tmp_path: Path) -> None:
    proj = tmp_path / "tp01"
    proj.mkdir()
    Manifest("tp", 1, "Graphes", ["report"], ["Me"], "graphes.md").save(proj)
    index = tmp_path / "index.md"
    index.write_text("# Algo\n\nMy own notes.\n")
    update_lesson_index(tmp_path)
    first = index.read_text()
    update_lesson_index(tmp_path)
    assert index.read_text() == first
    assert "My own notes." in first
    assert "- [[tp01/graphes|TP01 — Graphes]]" in first
    assert first.count(INDEX_BEGIN) == 1


def test_config_validation(tmp_path: Path) -> None:
    cfg = tmp_path / "config.yaml"
    cfg.write_text("usernme: x\n")
    with pytest.raises(C1Error, match="unknown key"):
        load_config(cfg)
    cfg.write_text("username: 3\n")
    with pytest.raises(C1Error, match="must be a str"):
        load_config(cfg)
    cfg.write_text("username: colin\n")
    assert load_config(cfg).username == "colin"


def test_output_name_for_group() -> None:
    m = Manifest(
        "tp",
        3,
        "T",
        ["report"],
        ["Me", "Alice Dupont"],
        "t.md",
        "Project 02 assignment.pdf",
    )
    ctx = Context(Path("/x"), m, Config(username="colin"))
    assert (
        ctx.output_name("{username}-rendu-{subject}")
        == "colin-alice_dupont-rendu-Project_02_assignment"
    )


def test_archive_respects_gitignore(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / ".gitignore").write_text(".venv/\nnode_modules/\n")
    for f in ["main.py", ".venv/lib/x.py", "node_modules/a/index.js", "src/util.py"]:
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / f).write_text("")
    files = project_files(tmp_path)
    assert files == [".gitignore", "main.py", "src/util.py"]
    assert has_code(files)
    out = make_zip(tmp_path, files, tmp_path / "rendu.zip")
    assert zipfile.ZipFile(out).namelist() == [
        "rendu/.gitignore",
        "rendu/main.py",
        "rendu/src/util.py",
    ]


def test_proj_and_submit_end_to_end(tmp_path: Path) -> None:
    home = tmp_path / "home"
    dl = home / "Downloads"
    lesson = home / "School" / "01_ALGO"
    for d in (dl, lesson):
        d.mkdir(parents=True)
    (dl / "Project 02 assignment.pdf").write_text("%PDF")
    (dl / "main.py").write_text("import json\n")
    cfg_dir = tmp_path / "cfg" / "c1"
    cfg_dir.mkdir(parents=True)
    (cfg_dir / "config.yaml").write_text(
        yaml.safe_dump(
            {"author": "Me Myself", "username": "me", "downloads_dir": str(dl)}
        )
    )
    env = {
        **os.environ,
        "XDG_CONFIG_HOME": str(tmp_path / "cfg"),
        "XDG_STATE_HOME": str(tmp_path / "st"),
    }
    run = lambda *a, cwd: subprocess.run(  # noqa: E731
        [sys.executable, "-m", "c1.cli", "-y", *a],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
    )

    r = run("proj", "tp", "--no-open", cwd=lesson)
    assert r.returncode == 0, r.stdout + r.stderr
    root = lesson / "tp01"
    assert sorted(p.name for p in root.iterdir()) == [
        ".c1.yaml",
        ".git",
        "Project 02 assignment.pdf",
        "main.py",
        "project_02_assignment.md",
        "pyproject.toml",
    ]
    report = (root / "project_02_assignment.md").read_text()
    assert "title: Project 02 assignment" in report and "- Me Myself" in report
    assert (
        "[[tp01/project_02_assignment|TP01 — Project 02 assignment]]"
        in (lesson / "index.md").read_text()
    )

    assert Manifest.load(root).features == ["python", "report"]

    if shutil.which("pandoc") and shutil.which("lualatex"):
        r = run("submit", cwd=root)
        assert r.returncode == 0, r.stdout + r.stderr
        assert (root / "dist" / "me-rendu-Project_02_assignment.pdf").exists()
    else:  # archive only: drop the report feature
        m = Manifest.load(root)
        m.features = ["python"]
        m.save(root)
        r = run("submit", cwd=root)
        assert r.returncode == 0, r.stdout + r.stderr
    names = zipfile.ZipFile(
        root / "dist" / "me-rendu-Project_02_assignment-src.zip"
    ).namelist()
    assert names == [
        "me-rendu-Project_02_assignment-src/main.py",
        "me-rendu-Project_02_assignment-src/pyproject.toml",
    ]


@pytest.mark.skipif(not shutil.which("pandoc"), reason="pandoc not installed")
@pytest.mark.parametrize("fmt", ["latex", "revealjs"])
def test_callouts_filter(tmp_path: Path, fmt: str) -> None:
    src = (
        "> [!warning]- Watch *out*\n> first line\n>\n> Body $x^2$\n\n"
        "> [!hint]\n> no title\n\n"
        "> plain quote\n"
    )
    out = subprocess.run(
        [
            "pandoc",
            "-f",
            "markdown",
            "-t",
            fmt,
            "--lua-filter",
            str(DATA / "callouts.lua"),
        ],
        input=src,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    if fmt == "latex":
        assert "\\begin{c1callout}{warning}{Watch \\emph{out}}" in out
        assert "\\begin{c1callout}{tip}{Hint}" in out
        assert "first line" in out and "\\(x^2\\)" in out
        assert "\\begin{quote}" in out
    else:
        assert 'class="callout callout-warning"' in out
        assert 'data-callout="hint"' in out
        assert "<blockquote>" in out


@pytest.mark.skipif(not shutil.which("pandoc"), reason="pandoc not installed")
def test_wikilinks_keep_text_only() -> None:
    out = subprocess.run(
        ["pandoc", "-f", "markdown+wikilinks_title_after_pipe", "-t", "html",
         "--lua-filter", str(DATA / "callouts.lua")],
        input="See [[other note|alias]] and [[plain]] and [web](https://x.org).",
        capture_output=True, text=True, check=True,
    ).stdout  # fmt: skip
    assert (
        out.strip() == '<p>See alias and plain and <a href="https://x.org">web</a>.</p>'
    )


@pytest.mark.skipif(not shutil.which("lualatex"), reason="lualatex not installed")
def test_report_pdf_has_no_missing_glyphs(tmp_path: Path) -> None:
    from c1.pandoc import render_pdf

    md = tmp_path / "r.md"
    md.write_text("---\ntitle: T\n---\n\n> [!note] Symboles\n> → ≤ ∈ ℕ ✓ ✗ « é »\n")
    m = Manifest("tp", 1, "T", ["report"], ["Me"], "r.md")
    ctx = Context(tmp_path, m, Config())
    render_pdf(md, tmp_path / "r.pdf", tmp_path, ctx.config)
    log = subprocess.run(
        ["pandoc", "r.md", "-o", "r.pdf", "--pdf-engine=lualatex", "--metadata-file",
         str(DATA / "metadata.yaml"), "--include-in-header", str(DATA / "header.tex"),
         "--lua-filter", str(DATA / "callouts.lua")],
        cwd=tmp_path, capture_output=True, text=True, check=True,
    ).stderr  # fmt: skip
    assert "Missing character" not in log


def test_parse_project_name() -> None:
    from c1.project import parse_project_name

    assert parse_project_name("tp03") == ("tp", 3)
    assert parse_project_name("TP 3") == ("tp", 3)
    assert parse_project_name("td_12") == ("td", 12)
    assert parse_project_name("Projet") == ("projet", None)
    assert parse_project_name("my project v2") == ("", None)


def test_existing_files_follow_gitignore(tmp_path: Path) -> None:
    from c1.project import ExistingFiles

    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    for f in ["main.py", ".venv/lib/x.py", "secret.txt", "sub/a.c"]:
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / f).write_text("x")
    (tmp_path / ".gitignore").write_text("secret.txt\n")
    files = ExistingFiles(tmp_path)
    assert files.names == [".gitignore", "main.py", "sub/a.c"]
    assert files.read_text("main.py") == "x"


def test_set_frontmatter_merges(tmp_path: Path) -> None:
    import datetime

    from c1.features.base import set_frontmatter

    md = tmp_path / "n.md"
    md.write_text("---\ntitle: Old\ndate: 2025-01-01\ntags: [a]\n---\n\n# Body\n")
    set_frontmatter(md, {"title": "New", "author": ["Me"], "date": "x"}, ("date",))
    front = yaml.safe_load(md.read_text().split("---")[1])
    assert front == {
        "title": "New", "author": ["Me"], "date": datetime.date(2025, 1, 1),
        "tags": ["a"],
    }  # fmt: skip
    assert md.read_text().endswith("---\n\n# Body\n")
    plain = tmp_path / "p.md"
    plain.write_text("# Just text\n")
    set_frontmatter(plain, {"title": "T"})
    assert plain.read_text() == "---\ntitle: T\n---\n\n# Just text\n"


def test_init_adopts_existing_folder(tmp_path: Path) -> None:
    school = tmp_path / "School"
    folder = school / "01_ALGO" / "TP 3"
    folder.mkdir(parents=True)
    (folder / "Graph search.pdf").write_text("%PDF")
    (folder / "notes.md").write_text("# Notes\n")
    (folder / "todo.md").write_text("---\ntitle: Things\ntags: [x]\n---\n- a\n")
    (folder / "README.md").write_text("# Readme\n")
    cfg_dir = tmp_path / "cfg" / "c1"
    cfg_dir.mkdir(parents=True)
    (cfg_dir / "config.yaml").write_text(
        yaml.safe_dump({"author": "Me", "username": "me", "school_dir": str(school)})
    )
    env = {
        **os.environ,
        "XDG_CONFIG_HOME": str(tmp_path / "cfg"),
        "XDG_STATE_HOME": str(tmp_path / "st"),
        "PWD": str(folder),
    }
    r = subprocess.run(
        [sys.executable, "-m", "c1.cli", "-y", "init", "--no-open"],
        cwd=folder, env=env, capture_output=True, text=True,
    )  # fmt: skip
    assert r.returncode == 0, r.stdout + r.stderr
    root = school / "01_ALGO" / "tp03"
    assert not folder.exists() and (root / ".git").is_dir()
    m = Manifest.load(root)
    assert (m.name, m.title, m.features) == ("tp03", "Graph search", ["report"])
    assert (m.report, m.subject_pdf) == ("notes.md", "Graph search.pdf")
    report = yaml.safe_load((root / "notes.md").read_text().split("---")[1])
    assert report["title"] == "Graph search" and report["author"] == ["Me"]
    assert report["sujet"] == "[[Graph search.pdf]]"
    assert (root / "notes.md").read_text().endswith("---\n\n# Notes\n")
    todo = yaml.safe_load((root / "todo.md").read_text().split("---")[1])
    assert (todo["title"], todo["author"], todo["tags"]) == ("Things", ["Me"], ["x"])
    assert "sujet" not in todo
    assert (root / "README.md").read_text() == "# Readme\n"
    index = (root.parent / "index.md").read_text()
    assert "[[tp03/notes|TP03 — Graph search]]" in index
    assert "cd ../tp03" in r.stdout

    r = subprocess.run(
        [sys.executable, "-m", "c1.cli", "-y", "init", "--no-open"],
        cwd=root, env=env, capture_output=True, text=True,
    )  # fmt: skip
    assert r.returncode == 1 and "already a c1 project" in r.stdout
