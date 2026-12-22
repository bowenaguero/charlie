from __future__ import annotations

import logging

import typer

from . import __version__
from .commands.check import check
from .commands.diff import diff
from .commands.explore import impact, show, uses
from .commands.index import index, reindex
from .commands.pack import pack
from .commands.search import search
from .commands.setup import setup
from .commands.status import status
from .core.config import Config
from .services.updater import UpdateChecker
from .utils.console import err, out

_ASK = "Ask about a component"
_REVIEW = "Review and clean up"
_BROWSE = "Look around"
_CONTENT = "Set up and refresh"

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
    if ctx.invoked_subcommand is None:
        _welcome(ctx)
        return
    UpdateChecker(Config(), err).notify_if_update_available()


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
app.command(hidden=True)(reindex)
