"""marimo notebooks: convert Jupyter notebooks, edit, export pruned submissions.

While working, the notebook imports a set of essentials (setup cell of the
template). On submit, a copy goes to dist/ with unused imports removed (ruff
F401) and their inline dependencies dropped, then is exported to .ipynb (with
outputs), .html and .pdf.

Dependencies live either inline in the notebook (PEP 723, `marimo --sandbox`;
the default) or in the project's pyproject.toml (essentials in the dev group).
"""

import ast
import os
import re
import shutil
import subprocess
import tomllib
from pathlib import Path
from string import Template

from ..ui import console, parallel, status

from .. import prompts
from ..archive import project_files
from ..errors import C1Error
from ..pandoc import resolve
from ..project import IncomingFiles
from .base import Context, Feature
from .python import (
    uv_add,
    distributions,
    imported_modules,
    is_marimo_notebook,
    is_marimo_source,
)

MARKER = "# c1: essentials"
HEADER_RE = re.compile(r"^# /// script\n(.*?)^# ///$\n?", re.MULTILINE | re.DOTALL)
EXPORTS = [("ipynb", ["--include-outputs"]), ("html", []), ("pdf", [])]
NEW_HEADER = '# /// script\n# requires-python = ">=3.12"\n# dependencies = []\n# ///\n'


# ------------------------------------------------------------------ source helpers


def inline_dependencies(text: str) -> list[str] | None:
    """Dependencies of the PEP 723 block, or None if there is no block."""
    match = HEADER_RE.search(text)
    if not match:
        return None
    toml = "".join(line.removeprefix("# ").removeprefix("#") + "\n"
                   for line in match.group(1).splitlines())  # fmt: skip
    return tomllib.loads(toml).get("dependencies", [])


def requirement_name(requirement: str) -> str:
    name = re.split(r"[\s<>=!~;\[@]", requirement, maxsplit=1)[0]
    return re.sub(r"[-_.]+", "-", name).lower()


def split_imports(text: str) -> tuple[set[str], set[str]]:
    """(modules imported by the notebook's own cells, modules of the c1 essentials).

    Works on line numbers of the parsed code: deleting the essentials lines
    could leave an empty `with app.setup:` block, which doesn't parse.
    """
    block, in_block = set(), False
    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if stripped.startswith(MARKER):
            in_block = True
        elif in_block and stripped.startswith(("import ", "from ")):
            block.add(number)
        else:
            in_block = False
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return set(), set()
    own, essentials = set(), set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            modules = imported_modules(ast.unparse(node))
            (essentials if node.lineno in block else own).update(modules)
    return own, essentials


def essential_imports(template: str) -> list[str]:
    """The import lines of the template's c1 essentials block."""
    lines, in_block = [], False
    for line in template.splitlines():
        stripped = line.strip()
        if stripped.startswith(MARKER):
            in_block = True
        elif in_block and stripped.startswith(("import ", "from ")):
            lines.append(stripped)
        elif in_block:
            break
    return lines


# The cell `marimo convert` adds to every converted notebook.
MO_CELL_RE = re.compile(
    r"^@app\.cell(?:\(.*\))?\ndef _\(\):\n"
    r"[ \t]*import marimo as mo\n\s*return \(mo,\)\n\n*",
    re.MULTILINE,
)


def inject_essentials(nb: Path, template: str) -> list[str]:
    """Put the essentials in the notebook's setup cell (its first cell).

    That cell imports marimo as mo, so a cell doing only that is removed. The
    setup cell (not a regular cell returning the names) keeps unused imports
    visible to ruff, which prunes them on submit. Other duplicates are left:
    marimo reports the name as defined twice and the user deletes one.
    """
    text = nb.read_text(encoding="utf-8")
    lines = essential_imports(template)
    if MARKER in text or not lines:
        return []
    block = [f"    {MARKER}. Unused ones are removed from the submitted copy."]
    block += [f"    {line}" for line in lines]
    setup = re.search(r"^with app\.setup.*:\n", text, re.MULTILINE)
    if setup:  # existing setup cell: prepend to it
        new = text[: setup.end()] + "\n".join(block) + "\n" + text[setup.end() :]
    else:
        app = re.search(r"^app = marimo\.App\(.*\)\n", text, re.MULTILINE)
        if not app:
            return []
        cell = "\n\nwith app.setup:\n" + "\n".join(block) + "\n"
        new = text[: app.end()] + cell + text[app.end() :]
    if any("import marimo as mo" in line for line in lines):
        new = MO_CELL_RE.sub("", new, count=1)
    nb.write_text(new, encoding="utf-8")
    return lines


def notebooks(root: Path) -> list[Path]:
    return [
        root / f
        for f in project_files(root)
        if f.endswith(".py")
        and not f.startswith("dist/")
        and is_marimo_notebook(root / f)
    ]


def _run(cmd: list[str], cwd: Path, what: str, echo: bool = True) -> None:
    if echo:
        console.print(f"[dim]$ {' '.join(cmd)}[/]")
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if result.returncode != 0:
        tail = "\n".join((result.stderr or result.stdout).strip().splitlines()[-15:])
        raise C1Error(f"{what} failed ($ {' '.join(cmd)}):\n{tail}")


# ------------------------------------------------------------------ pruning


def prune(source: Path, out: Path) -> list[str]:
    """Write `source` to `out` without c1's marker and unused imports.

    Returns the inline dependencies that were dropped (sandbox notebooks only).
    """
    text = "".join(
        line for line in source.read_text(encoding="utf-8").splitlines(keepends=True)
        if not line.strip().startswith(MARKER)
    )  # fmt: skip
    out.write_text(text, encoding="utf-8")
    if not shutil.which("ruff"):
        raise C1Error("ruff is not installed. Run `c1 doctor --install`.")
    subprocess.run(
        [
            "ruff",
            "check",
            "--isolated",
            "--quiet",
            "--select",
            "F401",
            "--fix",
            str(out),
        ],
        capture_output=True,
    )  # ruff exits 1 when unfixable issues remain: not an error here
    pruned = out.read_text(encoding="utf-8")
    declared = inline_dependencies(pruned)
    if not declared:
        return []
    still_used = {requirement_name(d) for d in distributions(imported_modules(pruned))}
    still_used.add("marimo")
    unused = [d for d in declared if requirement_name(d) not in still_used]
    if unused:
        names = [requirement_name(d) for d in unused]
        _run(["uv", "remove", "--quiet", "--script", str(out), *names], out.parent,
             "uv remove --script", echo=False)  # fmt: skip
    return unused


def confirm_dependencies(nb: Path, deps: list[str]) -> list[str]:
    if not deps:
        return []
    return prompts.checkbox(
        f"Dependencies of {nb.name} (from its imports):", [(d, d, True) for d in deps]
    )


# ------------------------------------------------------------------ feature


class Notebook(Feature):
    name = "notebook"
    label = "Notebook (marimo)"

    def detect(self, files: IncomingFiles) -> bool:
        return any(
            n.endswith(".ipynb")
            or (n.endswith(".py") and is_marimo_source(files.read_text(n)))
            for n in files.names
        )

    def setup(self, ctx: Context) -> None:
        root = ctx.root
        for f in project_files(root):
            ipynb = root / f
            if f.endswith(".ipynb") and not ipynb.with_suffix(".py").exists():
                _run(["marimo", "convert", f, "-o", str(Path(f).with_suffix(".py"))],
                     root, f"marimo convert {f}")  # fmt: skip
        found = notebooks(root)
        template = resolve("templates/notebook.py", root).read_text(encoding="utf-8")
        if not found:
            new = root / "notebook.py"
            new.write_text(Template(template).safe_substitute(title=ctx.manifest.title))
            found = [new]
        for nb in found:  # converted or downloaded notebooks get them too
            added = inject_essentials(nb, template)
            if added:
                console.print(
                    f"[green]✓[/] Essentials added to the setup cell of {nb.name}"
                )

        has_project = (root / "pyproject.toml").exists()
        if any(inline_dependencies(nb.read_text()) is not None for nb in found):
            sandbox = True
        elif has_project:
            sandbox = False
        else:
            sandbox = prompts.select(
                "Where should the notebook dependencies live?",
                [("In the notebook (marimo --sandbox, self-contained)", True),
                 ("In a project venv (pyproject.toml)", False)],
            )  # fmt: skip

        for nb in found:
            text = nb.read_text(encoding="utf-8")
            own, essentials = split_imports(text)
            needed = set(distributions(own)) | {"marimo"}
            dev = set(distributions(essentials)) - needed
            if sandbox:
                if inline_dependencies(text) is None:
                    nb.write_text(NEW_HEADER + text, encoding="utf-8")
                declared = {
                    requirement_name(d) for d in inline_dependencies(nb.read_text())
                }
                missing = sorted(
                    d for d in needed | dev if requirement_name(d) not in declared
                )
                uv_add(
                    confirm_dependencies(nb, missing), nb.parent, "--script", nb.name
                )
            else:
                if not (root / "pyproject.toml").exists():
                    _run(["uv", "init", "--bare", "--no-workspace", "--vcs", "none"],
                         root, "uv init")  # fmt: skip
                chosen = confirm_dependencies(nb, sorted(needed | dev))
                uv_add([d for d in chosen if d not in dev], root)
                uv_add([d for d in chosen if d in dev], root, "--dev")

    def archive_exclude(self, ctx: Context) -> list[str]:
        """Notebooks are delivered (pruned) in dist/, with their source .ipynb."""
        excluded = []
        for nb in notebooks(ctx.root):
            rel = nb.relative_to(ctx.root)
            excluded += [str(rel), str(rel.with_suffix(".ipynb"))]
        return excluded

    def build(self, ctx: Context) -> list[Path]:
        """Notebooks in parallel; each one pruned, then its exports in parallel."""

        def one_notebook(nb: Path) -> list[Path]:
            pruned = ctx.dist / nb.name
            with status(f"Pruning {nb.name}..."):
                prune(nb, pruned)
            sandbox = inline_dependencies(pruned.read_text()) is not None
            marimo = ["marimo"] if sandbox else ["uv", "run", "marimo"]
            flags = ["--sandbox"] if sandbox else []

            def export(spec: tuple[str, list[str]]) -> Path:
                fmt, extra = spec
                out = pruned.with_suffix(f".{fmt}")
                with status(f"Exporting {nb.name} to {fmt}..."):
                    cmd = [*marimo, "export", fmt, str(pruned), "-o", str(out)]
                    _run(
                        cmd + extra + flags,
                        ctx.root,
                        f"marimo export {fmt}",
                        echo=False,
                    )
                return out

            return [pruned, *parallel(export, EXPORTS)]

        built = parallel(one_notebook, notebooks(ctx.root))
        shutil.rmtree(ctx.dist / "__marimo__", ignore_errors=True)  # export cache
        return [out for outputs in built for out in outputs]

    def open(self, ctx: Context) -> bool:
        found = notebooks(ctx.root)
        if not found:
            return False
        nb = found[0]
        if len(found) > 1:
            nb = prompts.select(
                "Which notebook?", [(str(n.relative_to(ctx.root)), n) for n in found]
            )
        sandbox = inline_dependencies(nb.read_text()) is not None
        cmd = (
            ["marimo", "edit", "--sandbox", "uv"]
            if sandbox
            else ["uv", "run", "marimo", "edit"]
        )
        cmd.append(str(nb.relative_to(ctx.root)))
        console.print(f"[dim]$ {' '.join(cmd)}  (Ctrl-C to stop)[/]")
        os.chdir(ctx.root)
        os.execvp(cmd[0], cmd)
