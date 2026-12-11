"""Java projects: no build tool imposed, VS Code with the Java profile."""

import re
from pathlib import Path

from ..archive import project_files
from ..project import IncomingFiles
from .base import Context, Feature, open_in_vscode

BUILD_FILES = {"pom.xml", "build.gradle", "build.gradle.kts"}
MAIN_RE = re.compile(r"public\s+static\s+void\s+main\s*\(")


def java_sources(root: Path) -> list[str]:
    return [f for f in project_files(root) if f.endswith(".java")]


def main_class(root: Path) -> Path | None:
    """The source declaring `main`, else the first source."""
    sources = java_sources(root)
    for f in sources:
        if MAIN_RE.search((root / f).read_text(encoding="utf-8", errors="replace")):
            return root / f
    return root / sources[0] if sources else None


class Java(Feature):
    name = "java"
    label = "Java"
    code = True

    def detect(self, files: IncomingFiles) -> bool:
        return any(
            n.endswith(".java") or Path(n).name in BUILD_FILES for n in files.names
        )

    # No setup: no build tool is imposed. Maven/Gradle projects keep theirs.

    def open(self, ctx: Context) -> bool:
        main = main_class(ctx.root)
        return open_in_vscode(ctx, "java", [main] if main else [])
