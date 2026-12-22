"""c1: create school projects in the right place, and build what you submit."""

import os
import shutil
import subprocess
import time
from pathlib import Path

import typer
from .ui import console, parallel, status

from . import archive, gitsetup, prompts
from .config import (
    CONFIG_FILE,
    Config,
    load_config,
    load_state,
    render_default_config,
    save_state,
)
from .doctor import doctor as run_doctor
from .errors import C1Error
from .features import FEATURES, Context
from .features.base import frontmatter, set_frontmatter
from .features.report import report_extra
from .features.slides import build_html
from .manifest import MANIFEST, Manifest, find_root
from .pandoc import copy_user_templates
from .remote import setup_remote
from .project import (
    ExistingFiles,
    Incoming,
    IncomingFiles,
    gather,
    next_index,
    parse_project_name,
    recent_downloads,
    slugify,
    title_from_filename,
    update_lesson_index,
)

app = typer.Typer(no_args_is_help=True, add_completion=True)


@app.callback()
def _main(
    yes: bool = typer.Option(False, "--yes", "-y", help="Accept every default."),
) -> None:
    prompts.ASSUME_YES = yes


def _age(path: Path) -> str:
    minutes = int((time.time() - path.stat().st_mtime) // 60)
    return f"{minutes} min ago" if minutes < 60 else f"{minutes // 60} h ago"


def _open(ctx: Context) -> None:
    for name, feature in FEATURES.items():
        if name in ctx.manifest.features and feature.open(ctx):
            return


def _ask_subject(names: list[str]) -> str | None:
    pdfs = [n for n in names if n.lower().endswith(".pdf")]
    if len(pdfs) <= 1:
        return pdfs[0] if pdfs else None
    return (
        prompts.select(
            "Multiple PDFs were detected. Which one is the subject (report base)?",
            [(p, p) for p in pdfs] + [("None", "")],
        )
        or None
    )


def _ask_features(files: IncomingFiles | ExistingFiles) -> list[str]:
    if len(FEATURES) == 1:
        return list(FEATURES)
    return prompts.checkbox(
        "Features:", [(f.label, f.name, f.detect(files)) for f in FEATURES.values()]
    )


def _ask_authors(config: Config) -> list[str]:
    authors = [config.author]
    if prompts.select("Authors:", [("Just me", False), ("Group project", True)]):
        state = load_state()
        raw = prompts.text(
            "Co-authors (comma separated):", ", ".join(state.get("last_coauthors", []))
        )
        authors += [a.strip() for a in raw.split(",") if a.strip()]
    return authors


def _summary(manifest: Manifest, files: str) -> None:
    m = manifest
    subject = f", subject: {m.subject_pdf}" if m.subject_pdf else ""
    console.print(
        f"\n  [bold]{m.name}[/]  {m.title}\n"
        f"  features: {', '.join(m.features) or 'none'}\n"
        f"  authors:  {', '.join(m.authors)}\n"
        f"  files:    {files}{subject}"
    )


def _finish(ctx: Context, lesson_index: bool, open_: bool) -> None:
    """Set up every feature of a freshly written manifest, then the lesson index."""
    m = ctx.manifest
    failed = []
    for feature in m.features:
        try:
            FEATURES[feature].setup(ctx)
        except C1Error as e:  # keep the project: the feature can be redone
            console.print(f"[red]✗[/] {feature}: {e}")
            failed.append(feature)
    if any(FEATURES[f].code for f in m.features):
        setup_remote(ctx)
    if lesson_index:
        update_lesson_index(ctx.root.parent)
    if len(m.authors) > 1:
        save_state({**load_state(), "last_coauthors": m.authors[1:]})

    console.print(f"[green]✓[/] Created {ctx.root}")
    shell_dir = os.environ.get("PWD") or os.getcwd()  # stale if `init` renamed it
    if ctx.root != Path(shell_dir):
        console.print(f"  cd {os.path.relpath(ctx.root, shell_dir)}")
    for feature in failed:
        console.print(f"  then fix the error above and run: c1 add {feature}")
    if open_:
        _open(ctx)


@app.command()
def proj(
    category: str = typer.Argument(..., help="Folder prefix: cm, td, tp, ..."),
    open_: bool = typer.Option(
        True, "--open/--no-open", help="Open the project when done."
    ),
) -> None:
    """Create the next <category>NN project in the current lesson directory."""
    config = load_config()
    lesson = Path.cwd()
    if (lesson / MANIFEST).exists():
        raise C1Error(
            "This is a project directory: run `c1 proj` from the lesson directory."
        )
    category = category.lower()
    index = next_index(lesson, category)
    name = f"{category}{index:02d}"
    console.print(f"New project [bold cyan]{name}[/] in {lesson}\n")

    # --- questions (nothing is touched before the final confirmation)
    recent = recent_downloads(config.downloads_path)
    selected: list[Path] = []
    if recent:
        selected = prompts.checkbox(
            f"Files to take from {config.downloads_path}:",
            [
                (f"{f.name}  ({_age(f)})", f, time.time() - f.stat().st_mtime < 15 * 60)
                for f in recent
            ],
        )
    incoming = [
        Incoming(
            f,
            f.suffix.lower() == ".zip"
            and prompts.confirm(f"Extract {f.name}?", default=True),
        )
        for f in selected
    ]
    files = IncomingFiles(incoming)
    subject = _ask_subject(files.names)
    features = _ask_features(files)
    default_title = title_from_filename(Path(subject).stem) if subject else name.upper()
    title = prompts.text("Title:", default=default_title).strip() or default_title
    authors = _ask_authors(config)

    report = None
    if "report" in features:
        report = f"{slugify(Path(subject).stem)}.md" if subject else f"{name}.md"

    manifest = Manifest(category, index, title, features, authors, report, subject)
    _summary(manifest, f"{len(files.names)} from downloads")
    if not prompts.confirm("Create it?", default=True):
        raise typer.Abort()

    # --- actions
    root = lesson / name
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    gather(incoming, root)
    manifest.save(root)
    _finish(Context(root, manifest, config), lesson_index=True, open_=open_)


_NOT_REPORTS = {"readme.md", "index.md", "changelog.md", "license.md"}


@app.command()
def init(
    path: Path = typer.Argument(Path("."), help="Folder to adopt (default: here)."),
    open_: bool = typer.Option(
        True, "--open/--no-open", help="Open the project when done."
    ),
) -> None:
    """Turn an existing folder into a c1 project, from the files already in it."""
    config = load_config()
    root = path.expanduser().resolve()
    if not root.is_dir():
        raise C1Error(f"{root} is not a directory.")
    try:
        existing = find_root(root)
    except C1Error:
        existing = None
    if existing:
        raise C1Error(f"{existing} is already a c1 project.")
    console.print(f"Adopting [bold cyan]{root}[/]\n")

    created_git = not (root / ".git").exists()
    if created_git:  # removed again if the user backs out
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    try:
        manifest, notes, rename = _ask_adoption(root, config)
    except BaseException:
        if created_git:
            shutil.rmtree(root / ".git")
        raise

    # --- actions
    if rename:
        root = root.rename(root.parent / manifest.name)
    manifest.save(root)
    ctx = Context(root, manifest, config)
    for note in notes:
        if note == manifest.report:
            front = frontmatter(ctx, report_extra(ctx))
            set_frontmatter(root / note, front, keep=("date",))
        else:
            front = frontmatter(ctx) | {"title": title_from_filename(Path(note).stem)}
            set_frontmatter(root / note, front, keep=("title", "date"))
        console.print(f"[green]✓[/] Frontmatter set in {note}")
    in_school = root.parent.is_relative_to(config.school_path.resolve())
    _finish(ctx, lesson_index=in_school, open_=open_)


def _ask_adoption(root: Path, config: Config) -> tuple[Manifest, list[str], bool]:
    """`init` questions: (manifest, Markdown files to set up, rename the folder?)."""
    files = ExistingFiles(root)
    guessed_category, guessed_index = parse_project_name(root.name)
    category = prompts.text(
        "Category (cm, td, tp...):", default=guessed_category
    ).strip().lower()  # fmt: skip
    if not category.isalpha():
        raise C1Error("The category must be letters only, e.g. `tp`.")
    if guessed_index is None or category != guessed_category:
        default_index = next_index(root.parent, category)
    else:
        default_index = guessed_index
    raw_index = prompts.text("Number:", default=str(default_index)).strip()
    if not raw_index.isdigit():
        raise C1Error(f"'{raw_index}' is not a number.")
    index = int(raw_index)
    name = f"{category}{index:02d}"

    subject = _ask_subject([n for n in files.names if "/" not in n])
    features = _ask_features(files)
    default_title = (
        title_from_filename(Path(subject).stem)
        if subject
        else title_from_filename(root.name)
    )
    title = prompts.text("Title:", default=default_title).strip() or default_title
    authors = _ask_authors(config)

    markdown = [
        n for n in files.names
        if "/" not in n and n.endswith(".md") and n.lower() not in _NOT_REPORTS
    ]  # fmt: skip
    notes = []
    if markdown:
        notes = prompts.checkbox(
            "Markdown files to set up (title, authors, date frontmatter):",
            [(n, n, True) for n in markdown],
        )

    report = None
    if "report" in features:
        new = f"{slugify(Path(subject).stem)}.md" if subject else f"{name}.md"
        report = notes[0] if len(notes) == 1 else new
        if len(notes) > 1:
            report = prompts.select(
                "Which one is the report (built to PDF)?",
                [(n, n) for n in notes] + [(f"New file: {new}", new)],
            )

    rename = (
        root.name != name
        and not (root.parent / name).exists()
        and prompts.confirm(f"Rename {root.name}/ to {name}/?", default=True)
    )

    manifest = Manifest(category, index, title, features, authors, report, subject)
    _summary(manifest, f"{len(files.names)} already there")
    if notes:
        console.print(f"  notes:    {', '.join(notes)}")
    if not prompts.confirm("Adopt it?", default=True):
        raise typer.Abort()
    return manifest, notes, rename


@app.command()
def add(
    feature: str = typer.Argument(..., help=f"One of: {', '.join(FEATURES)}"),
) -> None:
    """Add a feature to the current project."""
    if feature not in FEATURES:
        raise C1Error(f"Unknown feature '{feature}'. Available: {', '.join(FEATURES)}")
    root = find_root(Path.cwd())
    manifest = Manifest.load(root)
    if feature not in manifest.features:
        manifest.features.append(feature)
    if feature == "report" and not manifest.report:
        manifest.report = f"{manifest.name}.md"
    manifest.save(root)
    ctx = Context(root, manifest, load_config())
    FEATURES[feature].setup(ctx)
    if FEATURES[feature].code:
        setup_remote(ctx)
    update_lesson_index(root.parent)
    console.print(f"[green]✓[/] {feature} added to {manifest.name}")


@app.command("open")
def open_cmd() -> None:
    """Open the current project in its editor."""
    _open(_current())


def _current() -> Context:
    root = find_root(Path.cwd())
    return Context(root, Manifest.load(root), load_config())


def _build(ctx: Context, names: list[str]) -> tuple[list[Path], list[str]]:
    """Build features in parallel; a failing feature doesn't stop the others."""

    def one(name: str) -> tuple[list[Path], str | None]:
        with status(f"Building {name}..."):
            try:
                return FEATURES[name].build(ctx), None
            except C1Error as e:
                return [], f"{name}: {e}"

    outputs: list[Path] = []
    failures: list[str] = []
    for built, failure in parallel(one, names):
        outputs += built
        if failure:
            failures.append(failure)
    return outputs, failures


def _report(ctx: Context, outputs: list[Path], failures: list[str]) -> None:
    for out in outputs:
        console.print(f"[green]✓[/] {out.relative_to(ctx.root)}")
    for failure in failures:
        console.print(f"[red]✗[/] {failure}")
    if failures:
        raise typer.Exit(1)
    if not outputs:
        console.print("Nothing to build.")


def source_files(ctx: Context) -> list[str]:
    """Files for the source archive: git-visible, minus what features deliver."""
    m = ctx.manifest
    excluded = {m.subject_pdf, m.report, MANIFEST, "dist/", ".c1/"}
    for name in m.features:
        excluded.update(FEATURES[name].archive_exclude(ctx))
    files = {e for e in excluded if e and not e.endswith("/")}
    folders = tuple(e for e in excluded if e and e.endswith("/"))
    return [
        f for f in archive.project_files(ctx.root)
        if f not in files and not f.startswith(folders)
    ]  # fmt: skip


@app.command()
def submit() -> None:
    """Build every submittable file into dist/ (nothing is uploaded)."""
    ctx = _current()
    outputs, failures = _build(ctx, ctx.manifest.features)
    sources = source_files(ctx)
    is_code = any(FEATURES[f].code for f in ctx.manifest.features)
    if sources and (is_code or archive.has_code(sources)):
        out = ctx.dist / f"{ctx.output_name(ctx.config.archive_name)}.zip"
        outputs.append(archive.make_zip(ctx.root, sources, out))
    _report(ctx, outputs, failures)


@app.command()
def build(feature: str = typer.Argument(..., help="Feature to build.")) -> None:
    """Build a single feature into dist/."""
    ctx = _current()
    if feature not in ctx.manifest.features:
        raise C1Error(f"'{feature}' is not a feature of {ctx.manifest.name}.")
    _report(ctx, *_build(ctx, [feature]))


@app.command()
def present() -> None:
    """Build the slides (HTML only) and open them in the browser."""
    ctx = _current()
    with status("Building slides..."):
        html = build_html(ctx)
    subprocess.Popen(
        ["xdg-open", html.as_uri()], stdout=subprocess.DEVNULL, start_new_session=True
    )


@app.command()
def config(
    templates: bool = typer.Option(
        False, "--templates", help="Copy the LaTeX/report templates to edit them."
    ),
) -> None:
    """Edit the configuration file (or get editable copies of the templates)."""
    if templates:
        copied = copy_user_templates()
        for path in copied:
            console.print(f"[green]✓[/] {path}")
        if not copied:
            console.print(
                "Templates already copied; edit them in ~/.config/c1/templates/."
            )
        return
    if not CONFIG_FILE.exists():
        CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.write_text(render_default_config(), encoding="utf-8")
    subprocess.run(
        [
            os.environ.get("VISUAL") or os.environ.get("EDITOR") or "nano",
            str(CONFIG_FILE),
        ]
    )
    load_config()  # validate
    console.print(f"[green]✓[/] {CONFIG_FILE} is valid")


@app.command()
def setup() -> None:
    """Install the c1 global gitignore for every repo under school_dir."""
    cfg = load_config()
    console.print(
        f"This symlinks {gitsetup.GITIGNORE}, writes {gitsetup.GITCONFIG}\n"
        "and adds to ~/.gitconfig:\n"
        f'  [includeIf "gitdir:{cfg.school_dir.rstrip("/")}/"]\n'
        f"      path = {gitsetup.GITCONFIG}\n"
        "[dim]In those repos, it replaces any core.excludesFile you set globally.[/]"
    )
    if not prompts.confirm("Proceed?", default=True):
        raise typer.Abort()
    for line in gitsetup.install(cfg):
        console.print(f"[green]✓[/] {line}")


@app.command()
def doctor(
    install: bool = typer.Option(
        False, "--install", help="Install what's missing (Fedora, Arch)."
    ),
) -> None:
    """Check external tools, VS Code profiles and git setup."""
    if not run_doctor(load_config(), install):
        raise typer.Exit(1)


def main() -> None:
    try:
        app()
    except C1Error as e:
        console.print(f"[red]Error:[/] {e}")
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
