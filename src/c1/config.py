"""User configuration (~/.config/c1/config.yaml) and persistent state."""

import getpass
import os
import pwd
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

import yaml

from .errors import C1Error


def _xdg(var: str, default: str) -> Path:
    return Path(os.environ.get(var) or Path.home() / default)


CONFIG_DIR = _xdg("XDG_CONFIG_HOME", ".config") / "c1"
CONFIG_FILE = CONFIG_DIR / "config.yaml"
STATE_FILE = _xdg("XDG_STATE_HOME", ".local/state") / "c1" / "state.yaml"


def _default_author() -> str:
    gecos = pwd.getpwuid(os.getuid()).pw_gecos.split(",")[0].strip()
    return gecos or getpass.getuser()


def _default_downloads() -> str:
    fr = Path.home() / "Téléchargements"
    return str(fr if fr.exists() else Path.home() / "Downloads")


@dataclass
class Config:
    author: str = field(default_factory=_default_author)
    username: str = field(default_factory=getpass.getuser)
    date_format: str = "%d-%m-%Y"
    pdf_name: str = "{username}-rendu-{subject}"
    archive_name: str = "{username}-rendu-{subject}-src"
    downloads_dir: str = field(default_factory=_default_downloads)
    school_dir: str = "~/Documents/School"
    git_remote_base: str = ""
    vscode_profiles: dict[str, str] = field(
        default_factory=lambda: {"python": "python", "js": "js", "java": "Java"}
    )

    @property
    def downloads_path(self) -> Path:
        return Path(self.downloads_dir).expanduser()

    @property
    def school_path(self) -> Path:
        return Path(self.school_dir).expanduser()


_COMMENTS = {
    "author": "Full name, shown on rendered documents",
    "username": "Short name, used in output file names",
    "date_format": "strftime format for rendered dates (frontmatter stays ISO)",
    "pdf_name": "Fields: {username} {subject} {category} {index} {date}",
    "archive_name": "Same fields as pdf_name (.zip is appended)",
    "downloads_dir": "Where downloaded subjects are picked from",
    "school_dir": "Root of school projects (scope of the c1 global gitignore)",
    "git_remote_base": "e.g. git@gitea.example.org:me  (empty: no remote is offered)",
    "vscode_profiles": "VS Code profile used for each code stack",
}


def render_default_config() -> str:
    lines = ["# c1 configuration. Delete a key to restore its default.", ""]
    for key, value in asdict(Config()).items():
        lines.append(f"# {_COMMENTS[key]}")
        lines.append(
            yaml.safe_dump({key: value}, allow_unicode=True, sort_keys=False).rstrip()
        )
        lines.append("")
    return "\n".join(lines)


def load_config(path: Path = CONFIG_FILE) -> Config:
    if not path.exists():
        return Config()
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        raise C1Error(f"{path}: invalid YAML\n{e}") from e
    if not isinstance(data, dict):
        raise C1Error(f"{path}: expected a mapping at top level")
    known = {f.name: f for f in fields(Config)}
    unknown = set(data) - set(known)
    if unknown:
        raise C1Error(f"{path}: unknown key(s): {', '.join(sorted(unknown))}")
    defaults = Config()
    for key, value in data.items():
        expected = type(getattr(defaults, key))
        if not isinstance(value, expected):
            raise C1Error(f"{path}: '{key}' must be a {expected.__name__}")
    return Config(**data)


def load_state() -> dict:
    if not STATE_FILE.exists():
        return {}
    return yaml.safe_load(STATE_FILE.read_text(encoding="utf-8")) or {}


def save_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(yaml.safe_dump(state, allow_unicode=True), encoding="utf-8")
