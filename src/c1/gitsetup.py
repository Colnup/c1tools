"""Global gitignore for school projects, scoped with git's includeIf.

~/.config/c1/gitignore  -> symlink to the packaged data/gitignore (updates with c1)
~/.config/c1/gitconfig  -> [core] excludesFile = ~/.config/c1/gitignore
~/.gitconfig            -> [includeIf "gitdir:<school_dir>/"]
                                path = ~/.config/c1/gitconfig
"""

import subprocess
from pathlib import Path

from .config import CONFIG_DIR, Config
from .errors import C1Error

PACKAGED = Path(__file__).parent / "data" / "gitignore"
GITIGNORE = CONFIG_DIR / "gitignore"
GITCONFIG = CONFIG_DIR / "gitconfig"


def include_key(config: Config) -> str:
    return f"includeIf.gitdir:{config.school_dir.rstrip('/')}/.path"


def include_installed(config: Config) -> bool:
    result = subprocess.run(
        ["git", "config", "--global", "--get", include_key(config)],
        capture_output=True, text=True,
    )  # fmt: skip
    return (
        result.returncode == 0 and Path(result.stdout.strip()).expanduser() == GITCONFIG
    )


def install(config: Config) -> list[str]:
    done = []
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    if GITIGNORE.is_symlink() or not GITIGNORE.exists():
        GITIGNORE.unlink(missing_ok=True)
        GITIGNORE.symlink_to(PACKAGED)
        done.append(f"{GITIGNORE} -> {PACKAGED}")
    elif GITIGNORE.resolve() != PACKAGED.resolve():
        raise C1Error(
            f"{GITIGNORE} is a regular file: remove it, then re-run `c1 setup`."
        )
    GITCONFIG.write_text(
        "# Managed by c1: applies to repos under school_dir only.\n"
        f"[core]\n\texcludesFile = {GITIGNORE}\n",
        encoding="utf-8",
    )
    done.append(f"wrote {GITCONFIG}")
    subprocess.run(
        ["git", "config", "--global", include_key(config), str(GITCONFIG)], check=True
    )
    done.append(f"git config --global {include_key(config)} {GITCONFIG}")
    return done
