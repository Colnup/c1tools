"""JavaScript/TypeScript projects: pnpm by default, nodemon for development."""

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from rich.console import Console

from .. import prompts
from ..archive import project_files
from ..errors import C1Error
from ..project import IncomingFiles, slugify
from .base import Context, Feature, open_in_vscode

console = Console()
JS_SUFFIXES = (".js", ".mjs", ".cjs", ".ts", ".mts", ".cts", ".jsx", ".tsx", ".vue")
MAIN_CANDIDATES = ["index", "main", "server", "app"]


@dataclass(frozen=True)
class Manager:
    name: str
    locks: tuple[str, ...]
    install: tuple[str, ...]
    add_dev: tuple[str, ...]


_PNPM = Manager("pnpm", ("pnpm-lock.yaml",), ("pnpm", "install"), ("pnpm", "add", "-D"))
_NPM = Manager(
    "npm",
    ("package-lock.json", "npm-shrinkwrap.json"),
    ("npm", "install"),
    ("npm", "install", "-D"),
)
_YARN = Manager("yarn", ("yarn.lock",), ("yarn", "install"), ("yarn", "add", "-D"))
_BUN = Manager(
    "bun", ("bun.lock", "bun.lockb"), ("bun", "install"), ("bun", "add", "-d")
)
MANAGERS = {m.name: m for m in [_PNPM, _NPM, _YARN, _BUN]}
IMPORTABLE = {"npm", "yarn"}  # lockfiles `pnpm import` understands


def read_package(root: Path) -> dict:
    if not (root / "package.json").exists():
        return {}
    try:
        return json.loads((root / "package.json").read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise C1Error(f"package.json is not valid JSON: {e}") from e


def write_package(root: Path, data: dict) -> None:
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    (root / "package.json").write_text(text, encoding="utf-8")


def current_manager(root: Path, package: dict) -> str | None:
    """From the packageManager field, else from the lockfile present."""
    field = package.get("packageManager", "")
    if field:
        return field.split("@", 1)[0]
    for m in MANAGERS.values():
        if any((root / lock).exists() for lock in m.locks):
            return m.name
    return None


def js_sources(root: Path) -> list[str]:
    return [f for f in project_files(root) if f.endswith(JS_SUFFIXES)]


def main_file(root: Path, package: dict) -> str | None:
    """package.json `main`, else index/main/server/app at the root or in src/."""
    declared = package.get("main")
    if declared and (root / declared).is_file():
        return declared
    sources = js_sources(root)
    for folder in ("", "src/"):
        for stem in MAIN_CANDIDATES:
            for suffix in JS_SUFFIXES:
                if f"{folder}{stem}{suffix}" in sources:
                    return f"{folder}{stem}{suffix}"
    return sources[0] if sources else None


def _run(cmd: list[str], root: Path) -> None:
    exe = shutil.which(cmd[0])
    if not exe:
        raise C1Error(f"{cmd[0]} is not installed. Run `c1 doctor --install`.")
    console.print(f"[dim]$ {' '.join(cmd)}[/]")
    if subprocess.run(cmd, cwd=root).returncode != 0:
        raise C1Error(f"`{' '.join(cmd)}` failed. Fix it, then run `c1 add js`.")


def _pnpm_version() -> str:
    return subprocess.run(
        ["pnpm", "--version"], capture_output=True, text=True, check=True
    ).stdout.strip()


def choose_manager(root: Path) -> Manager:
    """pnpm, migrating an existing npm/yarn/bun project unless the user declines."""
    pkg = root / "package.json"
    if not pkg.exists():
        _run(["pnpm", "init"], root)
        package = read_package(root)
        package["name"] = slugify(f"{root.parent.name}-{root.name}").replace("_", "-")
        write_package(root, package)
        return MANAGERS["pnpm"]

    current = current_manager(root, read_package(root))
    if current in (None, "pnpm"):
        return MANAGERS["pnpm"]
    if current not in MANAGERS:
        console.print(f"[yellow]Unknown package manager '{current}': using pnpm.[/]")
        return MANAGERS["pnpm"]
    if not prompts.confirm(f"This project uses {current}. Migrate it to pnpm?", True):
        return MANAGERS[current]

    old = MANAGERS[current]
    locks = [root / lock for lock in old.locks if (root / lock).exists()]
    if locks and current in IMPORTABLE:
        _run(["pnpm", "import"], root)  # keeps the locked versions
    elif locks:
        console.print(
            f"[yellow]pnpm can't import {locks[0].name}: versions re-resolved.[/]"
        )
    for lock in locks:
        lock.unlink()
    return MANAGERS["pnpm"]


class JavaScript(Feature):
    name = "js"
    label = "JavaScript / TypeScript (pnpm)"
    code = True

    def detect(self, files: IncomingFiles) -> bool:
        return any(
            Path(n).name == "package.json" or n.endswith(JS_SUFFIXES)
            for n in files.names
            if "node_modules/" not in n
        )

    def setup(self, ctx: Context) -> None:
        root = ctx.root
        manager = choose_manager(root)
        if manager.name == "pnpm":
            package = read_package(root)
            package["packageManager"] = f"pnpm@{_pnpm_version()}"
            write_package(root, package)
        _run(list(manager.install), root)

        package = read_package(root)
        declared = package.get("dependencies", {}) | package.get("devDependencies", {})
        if "nodemon" not in declared:
            _run([*manager.add_dev, "nodemon"], root)
            package = read_package(root)
        main = main_file(root, package)
        if not main:
            return
        if not (root / package.get("main", "")).is_file():  # e.g. pnpm init's index.js
            package["main"] = main
        scripts = package.setdefault("scripts", {})
        if "dev" not in scripts and not main.endswith((".ts", ".tsx", ".vue")):
            scripts["dev"] = f"nodemon {main}"
        write_package(root, package)

    def open(self, ctx: Context) -> bool:
        main = main_file(ctx.root, read_package(ctx.root))
        return open_in_vscode(ctx, "js", [ctx.root / main] if main else [])
