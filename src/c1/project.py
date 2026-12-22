"""Lesson-level operations: project numbering, downloads, lesson index.md."""

import re
import shutil
import time
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import Path

from .archive import project_files
from .manifest import MANIFEST, Manifest

INDEX_BEGIN = "<!-- c1:begin -->"
INDEX_END = "<!-- c1:end -->"
_PARTIAL_SUFFIXES = {".part", ".crdownload", ".tmp", ".download"}


def slugify(name: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", ascii_name.lower()).strip("_") or "untitled"


def title_from_filename(stem: str) -> str:
    return re.sub(r"[_\s]+", " ", stem).strip()


def next_index(lesson_dir: Path, category: str) -> int:
    pattern = re.compile(rf"^{re.escape(category)}(\d+)$", re.IGNORECASE)
    used = [
        int(m.group(1))
        for d in lesson_dir.iterdir()
        if d.is_dir() and (m := pattern.match(d.name))
    ]
    return max(used, default=0) + 1


# --------------------------------------------------------------------------- downloads


def recent_downloads(downloads: Path, max_age_hours: float = 24) -> list[Path]:
    if not downloads.is_dir():
        return []
    cutoff = time.time() - max_age_hours * 3600
    files = [
        f
        for f in downloads.iterdir()
        if not f.name.startswith(".")
        and f.suffix.lower() not in _PARTIAL_SUFFIXES
        and f.stat().st_mtime >= cutoff
    ]
    return sorted(files, key=lambda f: f.stat().st_mtime, reverse=True)


def _zip_members(archive: Path) -> list[tuple[zipfile.ZipInfo, str]]:
    """(member, destination relative path), flattening a single top-level folder."""
    with zipfile.ZipFile(archive) as zf:
        infos = [
            i
            for i in zf.infolist()
            if not i.is_dir() and not i.filename.startswith("__MACOSX/")
        ]
    tops = {i.filename.split("/", 1)[0] for i in infos}
    strip = len(tops) == 1 and all("/" in i.filename for i in infos)
    return [(i, i.filename.split("/", 1)[1] if strip else i.filename) for i in infos]


@dataclass
class Incoming:
    """A downloaded file selected for the new project."""

    source: Path
    extract: bool = False

    def resulting_names(self) -> list[str]:
        if self.extract:
            return [rel for _, rel in _zip_members(self.source)]
        return [self.source.name]

    def read_text(self, name: str, limit: int = 1 << 20) -> str:
        """Start of one resulting file, read in place (empty if unreadable)."""
        try:
            if not self.extract:
                with self.source.open("rb") as fh:
                    return fh.read(limit).decode("utf-8", "replace")
            for info, rel in _zip_members(self.source):
                if rel == name:
                    with zipfile.ZipFile(self.source) as zf, zf.open(info) as fh:
                        return fh.read(limit).decode("utf-8", "replace")
        except (OSError, zipfile.BadZipFile):
            pass
        return ""


class IncomingFiles:
    """What a new project will contain, readable before anything is moved."""

    def __init__(self, items: list[Incoming]) -> None:
        self._owner = {n: item for item in items for n in item.resulting_names()}

    @property
    def names(self) -> list[str]:
        return list(self._owner)

    def read_text(self, name: str) -> str:
        return self._owner[name].read_text(name)


class ExistingFiles:
    """The files of an existing folder, with the same interface as IncomingFiles."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self._names = project_files(root)

    @property
    def names(self) -> list[str]:
        return self._names

    def read_text(self, name: str, limit: int = 1 << 20) -> str:
        try:
            with (self.root / name).open("rb") as fh:
                return fh.read(limit).decode("utf-8", "replace")
        except OSError:
            return ""


_PROJECT_NAME_RE = re.compile(r"^([a-z]+)[\s_-]*(\d+)$", re.IGNORECASE)


def parse_project_name(name: str) -> tuple[str, int | None]:
    """('tp', 3) for 'TP_03', ('projet', None) for 'Projet', ('', None) otherwise."""
    name = name.strip()
    if m := _PROJECT_NAME_RE.match(name):
        return m.group(1).lower(), int(m.group(2))
    return (name.lower() if name.isascii() and name.isalpha() else ""), None


def gather(items: list[Incoming], dest: Path) -> list[Path]:
    """Move (or extract then delete) each item into `dest`. Never overwrites."""
    created: list[Path] = []
    for item in items:
        if item.extract:
            with zipfile.ZipFile(item.source) as zf:
                for info, rel in _zip_members(item.source):
                    target = (dest / rel).resolve()
                    if not target.is_relative_to(dest.resolve()) or target.exists():
                        continue  # zip-slip guard / no overwrite
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(info) as src, target.open("wb") as out:
                        shutil.copyfileobj(src, out)
                    created.append(target)
            item.source.unlink()
        else:
            target = dest / item.source.name
            if not target.exists():
                shutil.move(item.source, target)
                created.append(target)
    return created


# --------------------------------------------------------------------------- index.md


def _index_lines(lesson_dir: Path) -> list[str]:
    projects = [
        (Manifest.load(d), d) for d in lesson_dir.iterdir() if (d / MANIFEST).is_file()
    ]
    projects.sort(key=lambda p: (p[0].category, p[0].index))
    lines = []
    for m, d in projects:
        label = f"{m.name.upper()} — {m.title}"
        if m.report:
            target = f"{d.name}/{Path(m.report).stem}"
            lines.append(f"- [[{target}|{label}]]")
        else:
            lines.append(f"- {label}")
    return lines


def update_lesson_index(lesson_dir: Path) -> Path:
    """Regenerate the c1-managed region of `<lesson>/index.md`, keeping the rest."""
    index = lesson_dir / "index.md"
    region = "\n".join([INDEX_BEGIN, *_index_lines(lesson_dir), INDEX_END])
    if not index.exists():
        index.write_text(
            f"# {title_from_filename(lesson_dir.name)}\n\n{region}\n", encoding="utf-8"
        )
        return index
    content = index.read_text(encoding="utf-8")
    pattern = re.compile(
        re.escape(INDEX_BEGIN) + r".*?" + re.escape(INDEX_END), re.DOTALL
    )
    if pattern.search(content):
        content = pattern.sub(lambda _: region, content, count=1)
    else:
        content = content.rstrip("\n") + "\n\n" + region + "\n"
    index.write_text(content, encoding="utf-8")
    return index
