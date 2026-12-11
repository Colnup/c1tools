"""Optional git remote for code submitted through a git server."""

import subprocess

from rich.console import Console

from . import prompts
from .features.base import Context
from .project import slugify

console = Console()


def setup_remote(ctx: Context) -> None:
    base = ctx.config.git_remote_base.rstrip("/")
    if not base:
        return
    has_origin = subprocess.run(
        ["git", "remote", "get-url", "origin"], cwd=ctx.root, capture_output=True
    )
    if has_origin.returncode == 0:
        return
    if not prompts.confirm("Is the code submitted through a git repository?", False):
        return
    default = slugify(f"{ctx.root.parent.name}-{ctx.manifest.name}").replace("_", "-")
    repo = prompts.text("Repository name:", default) or default
    url = f"{base}/{repo}.git"
    subprocess.run(["git", "remote", "add", "origin", url], cwd=ctx.root, check=True)
    console.print(
        f"[green]✓[/] origin = {url}  [dim](create it on the server if "
        "push-to-create is disabled)[/]"
    )
