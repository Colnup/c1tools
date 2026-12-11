"""Source archives that follow git ignore rules (project + c1 global gitignore)."""

import subprocess
import zipfile
from pathlib import Path

from .errors import C1Error

# Also applied outside school_dir, where the scoped global gitignore is not.
C1_GITIGNORE = Path(__file__).parent / "data" / "gitignore"

CODE_SUFFIXES = {
    ".py", ".ipynb", ".js", ".mjs", ".cjs", ".ts", ".jsx", ".tsx", ".vue", ".java",
    ".kt", ".c", ".h", ".cpp", ".hpp", ".cc", ".rs", ".go", ".sh", ".sql", ".php",
    ".rb", ".hs", ".ml", ".pl", ".r", ".m", ".scala", ".cs", ".html", ".css",
}  # fmt: skip
CODE_FILES = {
    "pyproject.toml",
    "package.json",
    "pom.xml",
    "build.gradle",
    "Makefile",
    "justfile",
}


def project_files(root: Path) -> list[str]:
    """Tracked + untracked non-ignored files, relative to `root` (no commit needed)."""
    result = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard",
         f"--exclude-from={C1_GITIGNORE}", "-z"],
        cwd=root, capture_output=True, text=True,
    )  # fmt: skip
    if result.returncode != 0:
        raise C1Error(f"git ls-files failed in {root}:\n{result.stderr.strip()}")
    return sorted(
        f for f in result.stdout.split("\0")
        if f and not f.endswith("/") and (root / f).is_file()
    )  # fmt: skip


def has_code(files: list[str]) -> bool:
    return any(
        Path(f).suffix.lower() in CODE_SUFFIXES or Path(f).name in CODE_FILES
        for f in files
    )


def make_zip(root: Path, files: list[str], out: Path) -> Path:
    """Zip `files` under a top-level folder named after the archive."""
    top = out.stem
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in files:
            zf.write(root / f, f"{top}/{f}")
    return out
