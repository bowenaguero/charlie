from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.markup import escape

from ..core.config import DEFAULT_ENVIRONMENT, Config, chosen_environment
from ..graph.builder import IndexStats
from ..services.content import ContentError, can_pull, refresh, use_folder
from ..utils.console import err, fail, out

_MAX_UNREADABLE = 5


def index(
    path: Annotated[
        Path | None,
        typer.Argument(
            exists=True,
            file_okay=False,
            resolve_path=True,
            help="A content repo, Packs folder or demisto-sdk download. Leave it out to refresh the current one.",
            show_default=False,
        ),
    ] = None,
    pull: Annotated[
        bool, typer.Option("--pull", help="Get the latest content first (git pull, or download from XSOAR again)")
    ] = False,
    every: Annotated[bool, typer.Option("--all", help="Refresh every environment")] = False,
) -> None:
    """Index a folder, or refresh the index you have.

    Examples: charlie index ~/src/content, charlie index --pull
    """
    if every:
        _index_all(path, pull)
        return
    if path is not None:
        require_no_chosen_environment()
    cfg = Config(DEFAULT_ENVIRONMENT) if path is not None else Config()
    try:
        if path is not None and not pull:
            stats = use_folder(cfg, path)
        elif path is not None:
            fail("--pull refreshes the current content, so it does not take a path.", code=2)
        elif cfg.environment == DEFAULT_ENVIRONMENT and not cfg.is_configured:
            stats = use_folder(cfg, Path.cwd())
        else:
            stats = refresh(cfg, pull)
    except ContentError as exc:
        if cfg.environment != DEFAULT_ENVIRONMENT:
            fail(f"{cfg.environment}: {escape(str(exc))}.", _repair_hint(cfg))
        fail(
            f"{escape(str(exc))}.",
            "Give the folder that holds your Packs, or run [bold]charlie setup[/bold] to be guided through it.",
        )
    if path is not None:
        switch_to_default()
    print_stats(stats, cfg)


def index_command(cfg: Config) -> str:
    """The index command for this environment, for hints that are copied and run."""
    return "charlie index" if cfg.environment == cfg.current_environment else f"charlie --env {cfg.environment} index"


def require_no_chosen_environment() -> None:
    name = chosen_environment()
    if name:
        fail(
            f"--env {name} cannot be combined with a new source.",
            "Add an environment with: charlie env add NAME SOURCE. If CHARLIE_ENV is set, unset it first.",
            2,
        )


def switch_to_default() -> None:
    # The user just pointed Charlie at this content, so the next question should be answered from it.
    previous = Config().current_environment
    if previous != DEFAULT_ENVIRONMENT:
        Config().use_environment(DEFAULT_ENVIRONMENT)
        err.print(
            f"[dim]Switched from {previous} to the default environment. Go back: charlie env use {previous}[/dim]"
        )


def _index_all(path: Path | None, pull: bool) -> None:
    if path is not None or chosen_environment():
        fail("--all refreshes every environment, so it takes neither a path nor --env.", code=2)
    names = Config().environments
    if not names:
        fail("nothing is set up yet.", "Add an environment with: charlie env add NAME SOURCE")
    failed = [name for name in names if not _refresh_one(Config(name), pull)]
    if failed:
        fail(f"could not refresh {', '.join(failed)}. The rest are up to date.")


def _refresh_one(cfg: Config, pull: bool) -> bool:
    out.print(f"[bold]{cfg.environment}[/bold]")
    try:
        print_stats(refresh(cfg, pull and can_pull(cfg)), cfg)
    except ContentError as exc:
        err.print(f"[red]✗[/red] {escape(str(exc))}")
        return False
    return True


def _repair_hint(cfg: Config) -> str:
    if cfg.get_content_source() == "git" and not cfg.is_configured:
        return f"Fetch it again with: {index_command(cfg)} --pull"
    return f"To point it somewhere else, run charlie env remove {cfg.environment} and add it again."


def reindex() -> None:
    """Refresh the index. Kept for scripts; charlie index does the same."""
    index(path=None, pull=Config().get_content_source() == "xsoar")


def print_stats(stats: IndexStats, cfg: Config) -> None:
    root = cfg.repo_local_path
    out.print(
        f"[green]✓[/green] Indexed [bold]{stats.nodes:,}[/bold] components from {stats.files_indexed:,} files "
        f"in {stats.duration_s:.1f}s [dim]({escape(str(root))})[/dim]"
    )
    out.print(
        f"  {stats.edges:,} references: {stats.resolved:,} linked, {stats.builtin:,} to platform built-ins, "
        f"{stats.dangling:,} to content not in this repo"
    )
    if stats.unreadable:
        warn_unreadable(list(stats.unreadable), root)


def warn_unreadable(paths: list[Path], root: Path) -> None:
    noun = "file is not valid YAML or JSON and was" if len(paths) == 1 else "files are not valid YAML or JSON and were"
    err.print(f"[yellow]![/yellow] {len(paths)} {noun} skipped:")
    for path in paths[:_MAX_UNREADABLE]:
        err.print(f"    {escape(str(path.relative_to(root) if path.is_relative_to(root) else path))}")
    if len(paths) > _MAX_UNREADABLE:
        err.print(f"    … and {len(paths) - _MAX_UNREADABLE} more")
