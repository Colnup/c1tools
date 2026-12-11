"""reveal.js slide decks from Markdown (pandoc), PDF through decktape."""

import shutil
import subprocess
from pathlib import Path

from ..errors import C1Error
from ..pandoc import DATA, render_slides
from ..project import IncomingFiles
from .base import Context, Feature, markdown_document

SLIDES_DIR = "slides"
CHROMES = ["chromium-browser", "chromium", "google-chrome-stable", "google-chrome"]


def find_chrome() -> str | None:
    return next((p for c in CHROMES if (p := shutil.which(c))), None)


def build_html(ctx: Context) -> Path:
    md = ctx.root / SLIDES_DIR / "slides.md"
    if not md.exists():
        raise C1Error(f"{md} not found. Run `c1 add slides`.")
    return render_slides(md, ctx.dist / "slides.html", ctx.root, ctx.config)


def build_pdf(html: Path) -> Path:
    chrome = find_chrome()
    if not chrome or not shutil.which("pnpm"):
        raise C1Error("slides PDF needs pnpm and Chromium. Run `c1 doctor --install`.")
    out = html.with_suffix(".pdf")
    cmd = [
        "pnpm", "dlx", "decktape", "reveal",
        "--chrome-path", chrome,
        html.as_uri(), str(out),
    ]  # fmt: skip
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise C1Error(f"decktape failed:\n{(result.stderr or result.stdout).strip()}")
    return out


class Slides(Feature):
    name = "slides"
    label = "Slides (reveal.js)"

    def detect(self, files: IncomingFiles) -> bool:
        return any(Path(n).parts[0] == SLIDES_DIR for n in files.names if "/" in n)

    def setup(self, ctx: Context) -> None:
        slides = ctx.root / SLIDES_DIR
        (slides / "media" / "img").mkdir(parents=True, exist_ok=True)
        md = slides / "slides.md"
        if not md.exists():
            md.write_text(markdown_document(ctx, "templates/slides.md"), "utf-8")
        justfile = slides / "Justfile"
        if not justfile.exists():
            shutil.copy2(DATA / "templates" / "Justfile", justfile)

    def archive_exclude(self, ctx: Context) -> list[str]:
        return [f"{SLIDES_DIR}/"]

    def build(self, ctx: Context) -> list[Path]:
        html = build_html(ctx)
        return [html, build_pdf(html)]
