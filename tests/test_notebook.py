import shutil
import subprocess
from pathlib import Path

import pytest

from c1.config import Config
from c1.features import FEATURES, Context
from c1.features.notebook import (
    essentials_block,
    inline_dependencies,
    notebooks,
    prune,
    requirement_name,
)
from c1.manifest import Manifest

TEMPLATE = (
    Path(__file__).parents[1] / "src" / "c1" / "data" / "templates" / "notebook.py"
)
HEADER = """# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "marimo>=0.26.1",
#     "numpy>=2.5",
#     "scikit-learn>=1.10",
#     "seaborn",
# ]
# ///
"""


def test_inline_dependencies() -> None:
    assert inline_dependencies("import marimo\n") is None
    assert inline_dependencies(HEADER + "import marimo\n") == [
        "marimo>=0.26.1", "numpy>=2.5", "scikit-learn>=1.10", "seaborn",
    ]  # fmt: skip


@pytest.mark.parametrize(
    ("req", "name"),
    [("scikit-learn>=1.10", "scikit-learn"), ("numpy", "numpy"),
     ("Foo_Bar[x] ; python_version<'4'", "foo-bar"), ("pkg @ https://x", "pkg")],
)  # fmt: skip
def test_requirement_name(req: str, name: str) -> None:
    assert requirement_name(req) == name


def test_essentials_block_from_template() -> None:
    without, names = essentials_block(TEMPLATE.read_text())
    assert names == {
        "marimo",
        "matplotlib",
        "numpy",
        "pandas",
        "seaborn",
        "sklearn",
        "wigglystuff",
    }
    assert "import numpy" not in without and "with app.setup:" in without


def with_cell(code: str) -> str:
    """The template plus one cell running `code`."""
    main = 'if __name__ == "__main__":'
    cell = f"@app.cell\ndef _():\n    {code}\n    return\n\n\n"
    return TEMPLATE.read_text().replace(main, cell + main)


def _git_project(tmp_path: Path) -> Context:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    m = Manifest("tp", 4, "Analyse", ["notebook"], ["Me"])
    return Context(tmp_path, m, Config())


def test_notebooks_and_archive_exclusion(tmp_path: Path) -> None:
    ctx = _git_project(tmp_path)
    (tmp_path / "nb.py").write_text(TEMPLATE.read_text())
    (tmp_path / "nb.ipynb").write_text("{}")
    (tmp_path / "script.py").write_text("print()")
    (tmp_path / "dist").mkdir()
    (tmp_path / "dist" / "nb.py").write_text(TEMPLATE.read_text())
    assert notebooks(tmp_path) == [tmp_path / "nb.py"]
    assert FEATURES["notebook"].archive_exclude(ctx) == ["nb.py", "nb.ipynb"]


@pytest.mark.skipif(not shutil.which("ruff"), reason="ruff not installed")
def test_prune_without_inline_header(tmp_path: Path) -> None:
    src = tmp_path / "nb.py"
    src.write_text(with_cell("sns.set_theme()"))
    assert prune(src, tmp_path / "out.py") == []
    out = (tmp_path / "out.py").read_text()
    assert "c1: essentials" not in out
    assert "import seaborn as sns" in out and "import marimo as mo" in out
    for gone in ["numpy", "pandas", "sklearn", "wigglystuff", "matplotlib"]:
        assert f"import {gone}" not in out and f"from {gone}" not in out


@pytest.mark.skipif(not shutil.which("ruff"), reason="ruff not installed")
def test_prune_drops_unused_inline_dependencies(tmp_path: Path) -> None:
    src = tmp_path / "nb.py"
    src.write_text(HEADER + with_cell("np.zeros(1)"))
    dropped = prune(src, tmp_path / "out.py")
    assert sorted(dropped) == ["scikit-learn>=1.10", "seaborn"]
    assert inline_dependencies((tmp_path / "out.py").read_text()) == [
        "marimo>=0.26.1", "numpy>=2.5",
    ]  # fmt: skip
