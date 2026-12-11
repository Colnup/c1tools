from pathlib import Path

from c1.features.python import imported_modules, infer_dependencies, main_file


def test_imported_modules_ignores_relative_and_bad_syntax() -> None:
    src = "import os, numpy.linalg as la\nfrom sklearn import svm\nfrom . import x\n"
    assert imported_modules(src) == {"os", "numpy", "sklearn"}
    assert imported_modules("def (") == set()


def test_infer_dependencies(tmp_path: Path) -> None:
    (tmp_path / "helpers").mkdir()
    files = {
        "main.py": (
            "import json, cv2, helpers, utils\nfrom PIL import Image\nimport numpy"
        ),
        "utils.py": "from __future__ import annotations\nimport yaml\n",
        "helpers/__init__.py": "",
    }
    for name, text in files.items():
        (tmp_path / name).write_text(text)
    sources = [tmp_path / n for n in files]
    deps = infer_dependencies(tmp_path, sources)
    assert deps == ["numpy", "opencv-python", "pillow", "pyyaml"]


def test_main_file(tmp_path: Path) -> None:
    a, b = tmp_path / "a.py", tmp_path / "b.py"
    a.write_text("x = 1")
    b.write_text("if __name__ == '__main__':\n    pass")
    assert main_file(tmp_path, [a, b]) == b
    assert main_file(tmp_path, []) is None


def test_open_in_vscode_args(tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
    import c1.features.base as base
    from c1.config import Config
    from c1.features import Context
    from c1.manifest import Manifest

    for f in ["sujet.pdf", "r.md", "main.py"]:
        (tmp_path / f).write_text("")
    calls = []
    monkeypatch.setattr(base.shutil, "which", lambda _: "/usr/bin/code")
    monkeypatch.setattr(base.subprocess, "Popen", lambda a, **_: calls.append(a))
    m = Manifest("tp", 1, "T", ["python"], ["Me"], "r.md", "sujet.pdf")
    base.open_in_vscode(
        Context(tmp_path, m, Config()), "python", [tmp_path / "main.py"]
    )
    assert calls == [
        ["code", "--profile", "python", str(tmp_path)]
        + [str(tmp_path / f) for f in ["sujet.pdf", "r.md", "main.py"]]
    ]


def test_uv_add_skips_unknown_packages(tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
    import subprocess

    import c1.features.python as py

    calls = []

    def fake_run(cmd: list[str], **_: object) -> subprocess.CompletedProcess:
        calls.append(cmd)
        ok = "nopkg-xyz" not in cmd
        return subprocess.CompletedProcess(cmd, 0 if ok else 1)

    monkeypatch.setattr(py.subprocess, "run", fake_run)
    failed = py.uv_add(["numpy", "nopkg-xyz", "pandas"], tmp_path, "--script", "nb.py")
    assert failed == ["nopkg-xyz"]
    assert calls[0] == [
        "uv", "add", "--quiet", "--script", "nb.py", "numpy", "nopkg-xyz", "pandas"
    ]  # fmt: skip
    assert ["uv", "add", "--quiet", "--script", "nb.py", "pandas"] in calls
    assert py.uv_add([], tmp_path) == []


def test_alias_for_skfda() -> None:
    from c1.features.python import distributions

    assert distributions({"skfda", "prince", "statsmodels"}) == [
        "prince", "scikit-fda", "statsmodels"
    ]  # fmt: skip
