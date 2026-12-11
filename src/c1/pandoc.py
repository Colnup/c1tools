"""Template resolution and pandoc invocation."""

import datetime
import shutil
import subprocess
from pathlib import Path

import yaml

from .config import CONFIG_DIR, Config
from .errors import C1Error

ENGINE = "lualatex"
DATA = Path(__file__).parent / "data"
USER_TEMPLATES = CONFIG_DIR / "templates"
MD_FORMAT = "markdown+wikilinks_title_after_pipe+mark"
OVERRIDABLE = [
    "header.tex",
    "metadata.yaml",
    "callouts.css",
    "templates/report.md",
    "templates/slides.md",
    "templates/notebook.py",
]


def resolve(name: str, root: Path | None = None) -> Path:
    """Project `.c1/` > ~/.config/c1/templates/ > packaged default."""
    base = Path(name).name
    candidates = [USER_TEMPLATES / base, DATA / name]
    if root is not None:
        candidates.insert(0, root / ".c1" / base)
    return next(p for p in candidates if p.is_file())


def copy_user_templates() -> list[Path]:
    USER_TEMPLATES.mkdir(parents=True, exist_ok=True)
    copied = []
    for name in OVERRIDABLE:
        target = USER_TEMPLATES / Path(name).name
        if not target.exists():
            shutil.copy2(DATA / name, target)
            copied.append(target)
    return copied


def read_frontmatter(md: Path) -> dict:
    text = md.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return {}
    parts = text.split("\n---", 1)
    try:
        return yaml.safe_load(parts[0].removeprefix("---")) or {}
    except yaml.YAMLError:
        return {}


def _pandoc() -> str:
    exe = shutil.which("pandoc")
    if not exe:
        raise C1Error("pandoc is not installed. Run `c1 doctor --install`.")
    return exe


def render_pdf(md: Path, out: Path, root: Path, config: Config) -> Path:
    args = [
        _pandoc(), md.name, "-o", str(out),
        "-f", MD_FORMAT, "--standalone",
        f"--pdf-engine={ENGINE}",
        "--number-sections",
        "--include-in-header", str(resolve("header.tex", root)),
        "--metadata-file", str(resolve("metadata.yaml", root)),
        "--lua-filter", str(resolve("callouts.lua", root)),
        "--resource-path", str(md.parent),
    ]  # fmt: skip
    return _run(args + _date_args(md, config), md, out)


def render_slides(md: Path, out: Path, root: Path, config: Config) -> Path:
    """Self-contained reveal.js HTML (fetches reveal.js once, at build time)."""
    args = [
        _pandoc(), md.name, "-o", str(out),
        "-f", MD_FORMAT, "-t", "revealjs", "--standalone", "--embed-resources",
        "--mathml",  # renders natively in browsers: no MathJax to embed
        "--lua-filter", str(resolve("callouts.lua", root)),
        "--css", str(resolve("callouts.css", root)),
        "--resource-path", str(md.parent),
    ]  # fmt: skip
    return _run(args + _date_args(md, config), md, out)


def _date_args(md: Path, config: Config) -> list[str]:
    date = read_frontmatter(md).get("date")
    if isinstance(date, datetime.date):
        return ["-M", f"date={date.strftime(config.date_format)}"]
    return []


def _run(args: list[str], md: Path, out: Path) -> Path:
    result = subprocess.run(args, cwd=md.parent, capture_output=True, text=True)
    if result.returncode != 0:
        raise C1Error(f"pandoc failed on {md.name}:\n{result.stderr.strip()}")
    return out
