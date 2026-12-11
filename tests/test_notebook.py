import shutil
import subprocess
from pathlib import Path

import pytest

from c1.config import Config
from c1.features import FEATURES, Context
from c1.features.notebook import (
    inject_essentials,
    inline_dependencies,
    notebooks,
    prune,
    requirement_name,
    split_imports,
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


def test_split_imports_from_template() -> None:
    own, essentials = split_imports(TEMPLATE.read_text())
    assert essentials == {
        "marimo", "matplotlib", "numpy", "pandas", "seaborn", "sklearn", "wigglystuff"
    }  # fmt: skip
    assert own == {"marimo"}  # the module-level `import marimo`


def test_converted_notebook_keeps_its_own_imports(tmp_path: Path) -> None:
    nb = tmp_path / "tp.py"
    nb.write_text(
        "import marimo\n\napp = marimo.App()\n\n\n@app.cell\ndef _():\n"
        "    import pandas as pd\n    import prince\n"
        "    from skfda.representation.basis import FourierBasis\n    return\n"
    )
    assert inject_essentials(nb, TEMPLATE.read_text())[-1].startswith(
        "from wigglystuff"
    )
    text = nb.read_text()
    assert text.index("with app.setup:") < text.index("@app.cell")
    assert inject_essentials(nb, TEMPLATE.read_text()) == []  # idempotent
    own, essentials = split_imports(text)
    assert own == {"marimo", "pandas", "prince", "skfda"}
    assert {"wigglystuff", "sklearn"} <= essentials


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


CONVERTED = """import marimo

__generated_with = "0.26.1"
app = marimo.App()


@app.cell
def _():
    import marimo as mo

    return (mo,)


@app.cell
def _():
    import prince

    return


if __name__ == "__main__":
    app.run()
"""


def test_converted_mo_cell_merged_into_setup(tmp_path: Path) -> None:
    nb = tmp_path / "tp.py"
    nb.write_text(CONVERTED)
    inject_essentials(nb, TEMPLATE.read_text())
    text = nb.read_text()
    assert text.count("import marimo as mo") == 1
    assert text.index("with app.setup:") < text.index("@app.cell")
    assert "import prince" in text and text.count("@app.cell") == 1


@pytest.mark.skipif(not shutil.which("marimo"), reason="marimo not installed")
def test_real_conversion_has_no_duplicate_mo(tmp_path: Path) -> None:
    import json

    cell = {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": []}
    nbjson = {"cells": [{**cell, "source": ["import prince\n", "x = 1"]}],
              "metadata": {}, "nbformat": 4, "nbformat_minor": 5}  # fmt: skip
    (tmp_path / "tp.ipynb").write_text(json.dumps(nbjson))
    subprocess.run(["marimo", "convert", "tp.ipynb", "-o", "tp.py"], cwd=tmp_path,
                   check=True, capture_output=True)  # fmt: skip
    inject_essentials(tmp_path / "tp.py", TEMPLATE.read_text())
    check = subprocess.run(["marimo", "check", "tp.py"], cwd=tmp_path,
                           capture_output=True, text=True)  # fmt: skip
    assert "multiple-definitions" not in check.stdout + check.stderr
