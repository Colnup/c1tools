"""Any other code (C, Rust, Go, plain HTML/CSS...): git repo and VS Code."""

from pathlib import Path

from ..archive import CODE_SUFFIXES
from ..project import IncomingFiles
from .base import Context, Feature, open_in_vscode
from .js import JS_SUFFIXES

# Handled by the python, notebook, js and java features.
KNOWN_SUFFIXES = {".py", ".ipynb", ".java", *JS_SUFFIXES}
OTHER_SUFFIXES = CODE_SUFFIXES - KNOWN_SUFFIXES


class Code(Feature):
    name = "code"
    label = "Other code (git + VS Code)"
    code = True

    def detect(self, files: IncomingFiles) -> bool:
        return any(
            Path(n).suffix.lower() in OTHER_SUFFIXES
            for n in files.names
            if "node_modules/" not in n
        )

    def open(self, ctx: Context) -> bool:
        return open_in_vscode(ctx, "code", [])
