from __future__ import annotations

import logging
import sys
from pathlib import Path

import typer
from rich.markup import escape

from . import __version__
from .commands.check import check
from .commands.diff import diff
from .commands.explore import impact, show, uses
from .commands.index import index, reindex
from .commands.pack import pack
from .commands.search import search
from .commands.setup import setup
from .commands.skill import skill
from .commands.status import status
from .core.config import Config, override_root
from .services.remote import new_commits_on
from .services.updater import UpdateChecker
from .utils.console import err, out

_ASK = "Ask about a component"
_REVIEW = "Review and clean up"
_BROWSE = "Look around"
_CONTENT = "Set up and refresh"
# These choose the content themselves, so a root to answer from makes no sense for them.
_ROOTLESS_COMMANDS = ("setup", "index")
_CONTENT_COMMANDS = ("impact", "uses", "show", "diff", "check", "search", "pack")

app = typer.Typer(
    help="See what depends on what in your Cortex XSOAR content.",
    context_settings={"help_option_names": ["-h", "--help"]},
    rich_markup_mode="rich",
)


def _version_callback(value: bool) -> None:
    if value:
        out.print(f"charlie {__version__}")
        raise typer.Exit()


@app.callback(invoke_without_command=True)
def _main(
    ctx: typer.Context,
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Print debug logs to stderr."),
    root: Path | None = typer.Option(
        None,
        "--root",
        envvar="CHARLIE_ROOT",
        exists=True,
        file_okay=False,
        help="Answer from the content repo containing this folder instead of the configured one. Needs no setup.",
    ),
    version: bool | None = typer.Option(
        None,
        "--version",
        callback=_version_callback,
        is_eager=True,
        help="Show version and exit.",
        expose_value=False,
    ),
) -> None:
    if verbose:
        logging.basicConfig(level=logging.DEBUG, format="%(levelname)s %(name)s: %(message)s")
    _apply_root(ctx, root)
    if ctx.invoked_subcommand is None:
        _welcome(ctx)
        return
    # Scripts and agents cannot act on the notice, and the check can stall them when offline.
    if _is_terminal():
        UpdateChecker(Config(), err).notify_if_update_available()
        if ctx.invoked_subcommand in _CONTENT_COMMANDS:
            _notify_if_content_is_behind()


def _is_terminal() -> bool:
    return sys.stdout.isatty()


def _notify_if_content_is_behind() -> None:
    ref = new_commits_on(Config())
    if ref:
        err.print(f"[dim]{escape(ref)} has new commits. Run [cyan]charlie index --pull[/cyan] to get them.[/dim]\n")


def _apply_root(ctx: typer.Context, root: Path | None) -> None:
    if root is not None and ctx.invoked_subcommand in _ROOTLESS_COMMANDS:
        source = ctx.get_parameter_source("root")
        if source is not None and source.name == "COMMANDLINE":
            message = f"cannot be used with '{ctx.invoked_subcommand}'"
            raise typer.BadParameter(message, param_hint="--root")
        root = None
    override_root(root)


def _welcome(ctx: typer.Context) -> None:
    if Config().db_path.exists():
        typer.echo(ctx.get_help())
        return
    out.print("[bold]Charlie[/bold] shows what depends on what in your Cortex XSOAR content.\n")
    out.print("Nothing is indexed yet. Start with one of these:")
    out.print("  [cyan]charlie index PATH[/cyan]   if the content is already on this computer")
    out.print("  [cyan]charlie setup[/cyan]        to clone a repo, or download from a live XSOAR server")
    out.print("\n[dim]charlie --help lists every command.[/dim]")


app.command(rich_help_panel=_ASK)(impact)
app.command(rich_help_panel=_ASK)(uses)
app.command(rich_help_panel=_ASK)(show)
app.command(rich_help_panel=_REVIEW)(diff)
app.command(rich_help_panel=_REVIEW)(check)
app.command(rich_help_panel=_BROWSE)(search)
app.command(rich_help_panel=_BROWSE)(pack)
app.command(rich_help_panel=_BROWSE)(status)
app.command(rich_help_panel=_CONTENT)(setup)
app.command(rich_help_panel=_CONTENT)(index)
app.command(rich_help_panel=_CONTENT)(skill)
app.command(hidden=True)(reindex)
