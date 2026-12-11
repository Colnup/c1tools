"""Python projects managed with uv."""

import ast
import subprocess
import sys
import tomllib
from pathlib import Path

from rich.console import Console

from .. import prompts
from ..archive import project_files
from ..errors import C1Error
from ..pandoc import DATA
from ..project import IncomingFiles, slugify
from .base import Context, Feature, open_in_vscode

console = Console()


def is_marimo_source(text: str) -> bool:
    return "import marimo" in text and "marimo.App(" in text


def is_marimo_notebook(path: Path) -> bool:
    try:
        return is_marimo_source(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return False


def python_sources(root: Path) -> list[Path]:
    return [
        root / f
        for f in project_files(root)
        if f.endswith(".py") and not is_marimo_notebook(root / f)
    ]


def local_modules(root: Path, sources: list[Path]) -> set[str]:
    """Top-level names importable from the project itself."""
    names = set()
    for src in sources:
        rel = src.relative_to(root)
        names.add(rel.parts[0].removesuffix(".py"))
        if rel.parts[0] == "src" and len(rel.parts) > 1:
            names.add(rel.parts[1].removesuffix(".py"))
    return names


def imported_modules(source: str) -> set[str]:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return set()
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            found.add(node.module.split(".")[0])
    return found


def distributions(imports: set[str], local: set[str] = frozenset()) -> list[str]:
    """PyPI distributions for top-level import names (stdlib and `local` dropped)."""
    with (DATA / "import_aliases.toml").open("rb") as fh:
        aliases = tomllib.load(fh)
    third_party = imports - set(sys.stdlib_module_names) - local - {"__future__"}
    return sorted({aliases.get(name, name) for name in third_party}, key=str.lower)


def infer_dependencies(root: Path, sources: list[Path]) -> list[str]:
    """Third-party distributions imported by `sources` (stdlib and local excluded)."""
    imports: set[str] = set()
    for src in sources:
        imports |= imported_modules(src.read_text(encoding="utf-8", errors="replace"))
    return distributions(imports, local_modules(root, sources))


def main_file(root: Path, sources: list[Path]) -> Path | None:
    if (root / "main.py") in sources:
        return root / "main.py"
    for src in sources:
        if "__main__" in src.read_text(encoding="utf-8", errors="replace"):
            return src
    return sources[0] if sources else None


def _uv(*args: str, cwd: Path) -> None:
    console.print(f"[dim]$ uv {' '.join(args)}[/]")
    result = subprocess.run(["uv", *args], cwd=cwd)
    if result.returncode != 0:
        raise C1Error(
            f"`uv {' '.join(args)}` failed. Fix it, then run `c1 add python`."
        )


def uv_add(deps: list[str], cwd: Path, *flags: str) -> list[str]:
    """`uv add` deps; if the batch fails, add them one by one.

    Returns the ones uv could not add (usually an import name that differs from
    its PyPI name) after warning about them: never fatal.
    """
    if not deps:
        return []

    def add(names: list[str]) -> bool:
        cmd = ["uv", "add", "--quiet", *flags, *names]
        return subprocess.run(cmd, cwd=cwd, capture_output=True).returncode == 0

    console.print(f"[dim]$ uv add {' '.join([*flags, *deps])}[/]")
    if add(deps):
        return []
    failed = [d for d in deps if not add([d])]
    if failed:
        console.print(
            f"[yellow]Not added: {', '.join(failed)}[/] (not on PyPI under that name, "
            "or no compatible version). If the import name differs from the "
            f"package name, run: uv add {' '.join(flags)} <package>".replace("  ", " ")
        )
    return failed


class Python(Feature):
    name = "python"
    label = "Python (uv)"
    code = True

    def detect(self, files: IncomingFiles) -> bool:
        return any(
            Path(n).name in {"requirements.txt", "pyproject.toml"}
            or (n.endswith(".py") and not is_marimo_source(files.read_text(n)))
            for n in files.names
        )

    def setup(self, ctx: Context) -> None:
        root = ctx.root
        if not (root / "pyproject.toml").exists():
            _uv("init", "--bare", "--no-workspace", "--vcs", "none", "--name",
                slugify(f"{root.parent.name}-{ctx.manifest.name}").replace("_", "-"),
                cwd=root)  # fmt: skip
            requirements = root / "requirements.txt"
            if requirements.exists():
                _uv("add", "-r", "requirements.txt", cwd=root)
                if prompts.confirm(
                    "Delete requirements.txt (pyproject.toml replaces it)?", True
                ):
                    requirements.unlink()
            else:
                deps = infer_dependencies(root, python_sources(root))
                if deps:
                    chosen = prompts.checkbox(
                        "Dependencies detected from imports (uv add):",
                        [(d, d, True) for d in deps],
                    )
                    uv_add(chosen, root)

    def open(self, ctx: Context) -> bool:
        main = main_file(ctx.root, python_sources(ctx.root))
        return open_in_vscode(ctx, "python", [main] if main else [])
