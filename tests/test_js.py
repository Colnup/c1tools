import json
import subprocess
from pathlib import Path

import pytest

from c1 import prompts
from c1.archive import project_files
from c1.features import FEATURES
from c1.features import js
from c1.project import Incoming, IncomingFiles


def write(root: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    recorded: list[list[str]] = []
    monkeypatch.setattr(js, "_run", lambda cmd, root: recorded.append(cmd))
    return recorded


def test_current_manager(tmp_path: Path) -> None:
    assert js.current_manager(tmp_path, {"packageManager": "yarn@4.1.0"}) == "yarn"
    assert js.current_manager(tmp_path, {}) is None
    write(tmp_path, {"package-lock.json": "{}"})
    assert js.current_manager(tmp_path, {}) == "npm"


def test_main_file(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    write(tmp_path, {"lib/util.js": "", "src/server.ts": "", "z.js": ""})
    assert js.main_file(tmp_path, {}) == "src/server.ts"
    assert js.main_file(tmp_path, {"main": "missing.js"}) == "src/server.ts"
    assert js.main_file(tmp_path, {"main": "z.js"}) == "z.js"
    write(tmp_path, {"index.js": ""})
    assert js.main_file(tmp_path, {}) == "index.js"


def test_detect_ignores_node_modules(tmp_path: Path) -> None:
    write(tmp_path, {"a.py": "", "b.ts": "", "package.json": "{}"})
    assert not FEATURES["js"].detect(IncomingFiles([Incoming(tmp_path / "a.py")]))
    assert FEATURES["js"].detect(IncomingFiles([Incoming(tmp_path / "b.ts")]))
    assert FEATURES["js"].detect(IncomingFiles([Incoming(tmp_path / "package.json")]))


@pytest.mark.parametrize(
    ("lock", "expected_import"),
    [("package-lock.json", True), ("yarn.lock", True), ("bun.lockb", False)],
)
def test_migration_to_pnpm(
    tmp_path: Path,
    calls: list,
    monkeypatch: pytest.MonkeyPatch,
    lock: str,
    expected_import: bool,
) -> None:
    monkeypatch.setattr(prompts, "ASSUME_YES", True)
    write(tmp_path, {"package.json": "{}", lock: ""})
    assert js.choose_manager(tmp_path).name == "pnpm"
    assert (["pnpm", "import"] in calls) == expected_import
    assert not (tmp_path / lock).exists()


def test_declining_migration_keeps_manager(
    tmp_path: Path, calls: list, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(prompts, "confirm", lambda *a, **k: False)
    write(
        tmp_path,
        {"package.json": json.dumps({"packageManager": "yarn@4"}), "yarn.lock": ""},
    )
    assert js.choose_manager(tmp_path).name == "yarn"
    assert calls == [] and (tmp_path / "yarn.lock").exists()


def test_archive_drops_node_modules_without_any_gitignore(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    write(tmp_path, {"app.js": "", "node_modules/ms/index.js": "", "dist/x.zip": ""})
    assert project_files(tmp_path) == ["app.js"]
