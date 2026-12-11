"""`c1 doctor`: check external tools; `--install` on Fedora and Arch."""

import json
import shutil
import subprocess
import tomllib
from dataclasses import dataclass
from pathlib import Path

from rich.console import Console

from . import prompts
from .config import Config
from .gitsetup import GITCONFIG, include_installed
from .pandoc import DATA

console = Console()
PDF_EXTENSION = "tomoki1207.pdf"
VSCODE_STORAGE = Path.home() / ".config/Code/User/globalStorage/storage.json"
VSCODE_REPO = """[code]
name=Visual Studio Code
baseurl=https://packages.microsoft.com/yumrepos/vscode
enabled=1
autorefresh=1
type=rpm-md
gpgcheck=1
gpgkey=https://packages.microsoft.com/keys/microsoft.asc
"""


@dataclass
class Dep:
    name: str
    spec: dict

    def missing(self) -> list[str]:
        out = [b for b in self.spec.get("bin", []) if not shutil.which(b)]
        any_bin = self.spec.get("any_bin", [])
        if any_bin and not any(shutil.which(b) for b in any_bin):
            out.append(" or ".join(any_bin))
        if not out and self.spec.get("kpse"):
            for f in self.spec["kpse"]:
                found = subprocess.run(
                    ["kpsewhich", f], capture_output=True, text=True
                ).stdout
                if not found.strip():
                    out.append(f)
        if not out:
            for family in self.spec.get("fonts", []):
                found = subprocess.run(
                    ["fc-list", f":family={family}", "family"],
                    capture_output=True,
                    text=True,
                ).stdout
                if not found.strip():
                    out.append(family)
        return out


def load_deps() -> list[Dep]:
    with (DATA / "deps.toml").open("rb") as fh:
        return [Dep(name, spec) for name, spec in tomllib.load(fh).items()]


def distro() -> str | None:
    try:
        fields = dict(
            line.split("=", 1)
            for line in Path("/etc/os-release").read_text().splitlines()
            if "=" in line
        )
    except OSError:
        return None
    ids = {
        fields.get("ID", "").strip('"'),
        *fields.get("ID_LIKE", "").strip('"').split(),
    }
    return next((d for d in ("fedora", "arch") if d in ids), None)


def vscode_profiles() -> set[str]:
    try:
        data = json.loads(VSCODE_STORAGE.read_text())
    except (OSError, json.JSONDecodeError):
        return set()
    return {p.get("name") for p in data.get("userDataProfiles", [])}


def profile_has_pdf(profile: str) -> bool:
    result = subprocess.run(
        ["code", "--profile", profile, "--list-extensions"],
        capture_output=True,
        text=True,
    )
    return PDF_EXTENSION in result.stdout.lower().split()


def _status(ok: bool, label: str, detail: str = "") -> None:
    mark = "[green]✓[/]" if ok else "[red]✗[/]"
    console.print(f" {mark} {label}" + (f"  [dim]{detail}[/]" if detail else ""))


def _run(cmd: list[str], stdin: str | None = None) -> bool:
    console.print(f"[bold]$ {' '.join(cmd)}[/]")
    return subprocess.run(cmd, input=stdin, text=True).returncode == 0


def doctor(config: Config, install: bool) -> bool:
    deps = load_deps()
    missing: list[Dep] = []
    console.print("[bold]Tools[/]")
    for dep in deps:
        gone = dep.missing()
        _status(
            not gone,
            dep.name,
            f"missing {', '.join(gone)} (for {dep.spec['needed_for']})" if gone else "",
        )
        if gone:
            missing.append(dep)

    console.print("[bold]VS Code[/]")
    profiles = vscode_profiles() if shutil.which("code") else set()
    no_pdf: list[str] = []
    for stack, profile in config.vscode_profiles.items():
        if profile not in profiles:
            _status(
                False,
                f"profile '{profile}' ({stack})",
                "create it in VS Code: Profiles > New Profile",
            )
            continue
        has_pdf = profile_has_pdf(profile)
        _status(
            has_pdf,
            f"profile '{profile}' ({stack})",
            "" if has_pdf else f"no PDF viewer ({PDF_EXTENSION})",
        )
        if not has_pdf:
            no_pdf.append(profile)

    console.print("[bold]Git[/]")
    has_include = include_installed(config)
    _status(has_include, "c1 global gitignore", "" if has_include else "run `c1 setup`")
    if not GITCONFIG.exists() and has_include:
        _status(False, str(GITCONFIG), "missing: run `c1 setup`")

    healthy = not missing and not no_pdf and has_include
    if install and (missing or no_pdf):
        _install(missing, no_pdf)
    elif not healthy:
        console.print("\nRun [bold]c1 doctor --install[/] to install what's missing.")
    return healthy


def _install(missing: list[Dep], no_pdf: list[str]) -> None:
    system = distro()
    if system is None:
        console.print("[yellow]Automatic install supports Fedora and Arch only.[/]")
        return
    pkgs = [p for d in missing for p in d.spec.get(system, [])]
    uv_tools = [d.spec["uv_tool"] for d in missing if "uv_tool" in d.spec]
    need_code = any(d.name == "code" for d in missing)

    plan: list[str] = []
    if pkgs:
        plan.append(
            f"sudo dnf install -y {' '.join(pkgs)}" if system == "fedora"
            else f"sudo pacman -S --needed {' '.join(pkgs)}"
        )  # fmt: skip
    if need_code and system == "fedora":
        plan.append("add the Microsoft VS Code repo, then sudo dnf install -y code")
    plan += [f"uv tool install {t}" for t in uv_tools]
    plan += [f"code --profile {p} --install-extension {PDF_EXTENSION}" for p in no_pdf]

    if plan:
        console.print("\n[bold]Will run:[/]")
        for step in plan:
            console.print(f"  {step}")
        if not prompts.confirm("Proceed?", default=True):
            return
    if pkgs:
        cmd = (
            ["sudo", "dnf", "install", "-y"]
            if system == "fedora"
            else ["sudo", "pacman", "-S", "--needed"]
        )
        _run(cmd + pkgs)
    if need_code and system == "fedora":
        _run(
            [
                "sudo",
                "rpm",
                "--import",
                "https://packages.microsoft.com/keys/microsoft.asc",
            ]
        )
        _run(["sudo", "tee", "/etc/yum.repos.d/vscode.repo"], stdin=VSCODE_REPO)
        _run(["sudo", "dnf", "install", "-y", "code"])
    for tool in uv_tools:
        _run(["uv", "tool", "install", tool])
    for profile in no_pdf:
        _run(["code", "--profile", profile, "--install-extension", PDF_EXTENSION])
    if need_code and system == "arch":
        aur = next(d.spec["arch_aur"] for d in missing if d.name == "code")
        console.print(
            f"[yellow]VS Code is in the AUR: install it with your helper, "
            f"e.g. `paru -S {aur}`.[/]"
        )
