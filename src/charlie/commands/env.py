from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.markup import escape

from ..core.config import DEFAULT_ENVIRONMENT, Config, chosen_environment
from ..graph.store import read_meta
from ..services.content import ContentError
from ..services.environments import EnvironmentNameError, add_environment, check_exists, remove_environment
from ..utils.console import err, fail, out
from .index import print_stats
from .setup import URL_PREFIXES
from .status import ago, without_credentials

env = typer.Typer(help="Name several sources of content, such as prod and dev, and switch between them.")


def complete_environment(incomplete: str) -> list[str]:
    return [name for name in Config().environments if name.casefold().startswith(incomplete.casefold())]


ExistingName = Annotated[str, typer.Argument(help="Name of the environment", autocompletion=complete_environment)]


@env.command("add")
def add(
    name: Annotated[str, typer.Argument(help="What to call it, such as prod or dev")],
    source: Annotated[str, typer.Argument(help="A git URL or a folder on this computer")],
    branch: Annotated[
        str | None,
        typer.Option("--branch", "-b", help="Branch to read. Leave it out for the repo's default branch"),
    ] = None,
) -> None:
    """Add an environment, fetch its content and index it.

    Example: charlie env add dev https://github.com/acme/content.git --branch develop
    """
    try:
        stats = add_environment(name, _parse_source(source.strip(), branch), branch)
    except (ContentError, EnvironmentNameError) as exc:
        fail(f"{escape(str(exc))}.", "No environment was added.")
    print_stats(stats, Config(name))
    if Config().current_environment == name:
        out.print(f"\nCommands now answer from [bold]{name}[/bold].")
    else:
        out.print(f"\nAsk it once with [cyan]charlie --env {name} impact NAME[/cyan],")
        out.print(f"or switch to it with [cyan]charlie env use {name}[/cyan].")


@env.command("list")
def list_() -> None:
    """List the environments. The one that commands answer from is marked with *."""
    names = Config().environments
    if not names:
        out.print("No environments yet. Add one with [cyan]charlie env add NAME SOURCE[/cyan].")
        return
    active = Config().environment
    width = max(map(len, names))
    for name in names:
        marker = "*" if name == active else " "
        cfg = Config(name)
        out.print(f"{marker} [bold]{name:<{width}}[/bold]  {escape(_describe(cfg))}  [dim]{_indexed(cfg)}[/dim]")


@env.command("use")
def use(name: ExistingName) -> None:
    """Make an environment the one that commands answer from."""
    try:
        check_exists(name)
    except EnvironmentNameError as exc:
        fail(f"{escape(str(exc))}.")
    Config().use_environment(name)
    out.print(f"[green]✓[/green] Commands now answer from [bold]{name}[/bold].")
    override = chosen_environment()
    if override and override != name:
        err.print(f"[yellow]![/yellow] CHARLIE_ENV is set to {override}, which wins until you unset it.")


@env.command("remove")
def remove(name: ExistingName) -> None:
    """Forget an environment and delete Charlie's copy of it. A folder of your own is left alone."""
    was_current = Config().current_environment == name
    try:
        remove_environment(name)
    except EnvironmentNameError as exc:
        fail(f"{escape(str(exc))}.")
    out.print(f"[green]✓[/green] Removed [bold]{name}[/bold].")
    remaining = Config().environments
    if was_current and remaining and DEFAULT_ENVIRONMENT not in remaining:
        out.print("Choose another with [cyan]charlie env use NAME[/cyan].")
    elif was_current and remaining:
        out.print(f"Commands now answer from [bold]{DEFAULT_ENVIRONMENT}[/bold].")


def _parse_source(source: str, branch: str | None) -> str | Path:
    if source.startswith(URL_PREFIXES):
        return source
    folder = Path(source).expanduser()
    if folder.is_dir():
        if branch:
            fail("--branch needs a git URL.", "A folder is read as it is, with whichever branch is checked out.", 2)
        return folder.resolve()
    if source == "xsoar":
        fail("an environment cannot be a live XSOAR server yet.", "Download from one with: charlie setup xsoar")
    fail(f"'{escape(source)}' is not a folder or a git URL.")


def _describe(cfg: Config) -> str:
    source = cfg.get_content_source()
    if source == "local":
        return str(cfg.repo_local_path)
    if source == "xsoar":
        return "downloaded from XSOAR"
    url = without_credentials(cfg.get_repo_url() or str(cfg.managed_path))
    return f"{url} ({cfg.get_branch() or 'default branch'})"


def _indexed(cfg: Config) -> str:
    if not cfg.db_path.exists():
        return "not indexed"
    return f"indexed {ago(float(read_meta(cfg.db_path).get('indexed_at', 0)))}"
