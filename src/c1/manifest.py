"""The `.c1.yaml` project manifest: what a project is, for `submit` and `open`."""

from dataclasses import asdict, dataclass, field
from pathlib import Path

import yaml

from .errors import C1Error

MANIFEST = ".c1.yaml"


@dataclass
class Manifest:
    category: str
    index: int
    title: str
    features: list[str] = field(default_factory=list)
    authors: list[str] = field(default_factory=list)
    report: str | None = None
    subject_pdf: str | None = None

    @property
    def name(self) -> str:
        return f"{self.category}{self.index:02d}"

    def save(self, root: Path) -> None:
        (root / MANIFEST).write_text(
            yaml.safe_dump(asdict(self), allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )

    @classmethod
    def load(cls, root: Path) -> "Manifest":
        data = yaml.safe_load((root / MANIFEST).read_text(encoding="utf-8")) or {}
        try:
            return cls(**data)
        except TypeError as e:
            raise C1Error(f"{root / MANIFEST}: {e}") from e


def find_root(start: Path) -> Path:
    """Closest directory at or above `start` holding a manifest."""
    for d in (start, *start.parents):
        if (d / MANIFEST).is_file():
            return d
    raise C1Error(f"Not inside a c1 project (no {MANIFEST} found above {start}).")
