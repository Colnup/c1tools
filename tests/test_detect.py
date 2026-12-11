import zipfile
from pathlib import Path

from c1.features import FEATURES
from c1.project import Incoming, IncomingFiles

MARIMO = "import marimo\n\napp = marimo.App()\n"


def preselected(*items: Incoming) -> list[str]:
    files = IncomingFiles(list(items))
    return [name for name, f in FEATURES.items() if f.detect(files)]


def test_marimo_py_download_is_a_notebook_not_python(tmp_path: Path) -> None:
    (tmp_path / "tp4.py").write_text(MARIMO)
    assert preselected(Incoming(tmp_path / "tp4.py")) == ["notebook", "report"]


def test_plain_py_is_python(tmp_path: Path) -> None:
    (tmp_path / "main.py").write_text("import marimo  # only a library here\n")
    assert preselected(Incoming(tmp_path / "main.py")) == ["python", "report"]


def test_zip_contents_are_read_without_extracting(tmp_path: Path) -> None:
    zpath = tmp_path / "starter.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("starter/analyse.py", MARIMO)
        zf.writestr("starter/utils.py", "def f(): ...\n")
    item = Incoming(zpath, extract=True)
    assert preselected(item) == ["notebook", "python", "report"]
    assert item.read_text("analyse.py") == MARIMO
    assert item.read_text("missing.py") == ""
    assert zpath.exists()


def test_ipynb_is_a_notebook(tmp_path: Path) -> None:
    (tmp_path / "tp.ipynb").write_text("{}")
    assert preselected(Incoming(tmp_path / "tp.ipynb")) == ["notebook", "report"]
