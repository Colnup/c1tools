import subprocess
import urllib.parse
from pathlib import Path

from ..pandoc import render_pdf
from ..project import IncomingFiles
from .base import Context, Feature, markdown_document


def report_extra(ctx: Context) -> dict:
    """Report-only frontmatter: an Obsidian link to the subject."""
    subject = ctx.manifest.subject_pdf
    return {"sujet": f"[[{Path(subject).name}]]"} if subject else {}


def render_report(ctx: Context) -> str:
    return markdown_document(ctx, "templates/report.md", report_extra(ctx))


class Report(Feature):
    name = "report"
    label = "Report / notes (Markdown → PDF)"

    def detect(self, files: IncomingFiles) -> bool:
        return True

    def setup(self, ctx: Context) -> None:
        report = ctx.root / ctx.manifest.report
        if not report.exists():
            report.write_text(render_report(ctx), encoding="utf-8")

    def archive_exclude(self, ctx: Context) -> list[str]:
        return [ctx.manifest.report] if ctx.manifest.report else []

    def build(self, ctx: Context) -> list[Path]:
        out = ctx.dist / f"{ctx.output_name(ctx.config.pdf_name)}.pdf"
        return [render_pdf(ctx.root / ctx.manifest.report, out, ctx.root, ctx.config)]

    def open(self, ctx: Context) -> bool:
        path = (ctx.root / ctx.manifest.report).resolve()
        uri = "obsidian://open?path=" + urllib.parse.quote(str(path))
        subprocess.Popen(
            ["xdg-open", uri], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True,
        )  # fmt: skip
        return True
