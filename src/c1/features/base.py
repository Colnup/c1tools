import datetime
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from string import Template

import yaml

from ..config import Config
from ..errors import C1Error
from ..manifest import Manifest
from ..pandoc import resolve
from ..project import IncomingFiles, slugify


@dataclass
class Context:
    root: Path
    manifest: Manifest
    config: Config

    @property
    def dist(self) -> Path:
        d = self.root / "dist"
        d.mkdir(exist_ok=True)
        return d

    def output_name(self, template: str) -> str:
        """Fill a config name template (pdf_name, archive_name)."""
        m = self.manifest
        if m.subject_pdf:
            subject = re.sub(r"\s+", "_", Path(m.subject_pdf).stem.strip())
        else:
            subject = slugify(m.title)
        names = [self.config.username, *(slugify(a) for a in m.authors[1:])]
        return template.format(
            username="-".join(names),
            subject=subject,
            category=m.category,
            index=f"{m.index:02d}",
            date=datetime.date.today().strftime(self.config.date_format),
        )


def markdown_document(ctx: Context, template: str, extra: dict | None = None) -> str:
    """YAML frontmatter (title, authors, ISO date, `extra`) + a template body."""
    m = ctx.manifest
    front = {"title": m.title, "author": m.authors, "date": datetime.date.today()}
    front |= extra or {}
    body = Template(resolve(template, ctx.root).read_text(encoding="utf-8"))
    return (
        "---\n"
        + yaml.safe_dump(front, allow_unicode=True, sort_keys=False)
        + "---\n\n"
        + body.safe_substitute(title=m.title)
    )


def open_in_vscode(ctx: Context, stack: str, focus: list[Path]) -> bool:
    """Open the folder, subject PDF, report, then `focus` (last = active tab)."""
    if not shutil.which("code"):
        raise C1Error("VS Code (`code`) is not installed. Run `c1 doctor --install`.")
    m = ctx.manifest
    files = [ctx.root / f for f in (m.subject_pdf, m.report) if f] + focus
    args = ["code", str(ctx.root), *(str(f) for f in files if f.exists())]
    profile = ctx.config.vscode_profiles.get(stack)
    if profile:
        args[1:1] = ["--profile", profile]
    subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True


class Feature:
    name: str = ""
    label: str = ""
    code: bool = False  # a code stack: opens in VS Code, produces a source archive

    def detect(self, files: IncomingFiles) -> bool:
        """Should this feature be pre-selected, given the incoming files?"""
        return False

    def setup(self, ctx: Context) -> None:
        """Scaffold the feature in an existing project. Must be idempotent."""

    def archive_exclude(self, ctx: Context) -> list[str]:
        """Paths (files, or folders ending in /) kept out of the source archive."""
        return []

    def build(self, ctx: Context) -> list[Path]:
        """Write submittable artifacts into ctx.dist; return them."""
        return []

    def open(self, ctx: Context) -> bool:
        """Open the project for editing. Return True if something was opened."""
        return False
