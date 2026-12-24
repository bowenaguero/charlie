from __future__ import annotations

import logging
import sys
from pathlib import Path

import typer
from rich.markup import escape

from . import __version__
from .commands.check import check
from .commands.compare import compare
from .commands.diff import diff
from .commands.env import complete_environment, env
from .commands.explore import impact, show, uses
from .commands.index import index, index_command, reindex
from .commands.pack import pack
from .commands.search import search
from .commands.setup import setup
from .commands.skill import skill
from .commands.status import status
from .core.config import Config, override_environment, override_root
from .services.environments import EnvironmentNameError, check_exists
from .services.remote import new_commits_on
from .services.updater import UpdateChecker
from .utils.console import err, out

_ASK = "Ask about a component"
_REVIEW = "Review and clean up"
_BROWSE = "Look around"
_CONTENT = "Set up and refresh"
# These choose the content themselves, so a root to answer from makes no sense for them.
_ROOTLESS_COMMANDS = ("setup", "index", "env", "compare")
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
    environment: str | None = typer.Option(
        None,
        "--env",
        envvar="CHARLIE_ENV",
        metavar="NAME",
        autocompletion=complete_environment,
        help="Answer from this environment instead of the current one. See charlie env.",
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
    if root is not None and environment and ctx.invoked_subcommand not in _ROOTLESS_COMMANDS:
        root, environment = _choose_source(ctx, root, environment)
    _apply_root(ctx, root)
    _apply_environment(ctx, environment)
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
    cfg = Config()
    ref = new_commits_on(cfg)
    if ref:
        err.print(
            f"[dim]{escape(ref)} has new commits. Run [cyan]{index_command(cfg)} --pull[/cyan] to get them.[/dim]\n"
        )


def _choose_source(ctx: typer.Context, root: Path, environment: str) -> tuple[Path | None, str | None]:
    # An option typed on the command line beats a variable that was exported earlier.
    root_typed, environment_typed = _is_typed(ctx, "root"), _is_typed(ctx, "environment")
    if root_typed == environment_typed:
        raise typer.BadParameter("cannot be combined with --root", param_hint="--env")  # noqa: TRY003
    return (root, None) if root_typed else (None, environment)


def _is_typed(ctx: typer.Context, parameter: str) -> bool:
    source = ctx.get_parameter_source(parameter)
    return source is not None and source.name == "COMMANDLINE"


def _apply_environment(ctx: typer.Context, name: str | None) -> None:
    override_environment(None)
    if ctx.invoked_subcommand == "compare":
        if _is_typed(ctx, "environment"):
            raise typer.BadParameter("compare names both environments itself", param_hint="--env")  # noqa: TRY003
        return
    if not name:
        return
    try:
        check_exists(name)
    except EnvironmentNameError as exc:
        # CHARLIE_ENV may name an environment that is about to be added.
        if ctx.invoked_subcommand == "env":
            return
        raise typer.BadParameter(str(exc), param_hint="--env") from exc
    override_environment(name)


def _apply_root(ctx: typer.Context, root: Path | None) -> None:
    if root is not None and ctx.invoked_subcommand in _ROOTLESS_COMMANDS:
        if _is_typed(ctx, "root"):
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
app.command(rich_help_panel=_REVIEW)(compare)
app.command(rich_help_panel=_REVIEW)(check)
app.command(rich_help_panel=_BROWSE)(search)
app.command(rich_help_panel=_BROWSE)(pack)
app.command(rich_help_panel=_BROWSE)(status)
app.command(rich_help_panel=_CONTENT)(setup)
app.command(rich_help_panel=_CONTENT)(index)
app.add_typer(env, name="env", rich_help_panel=_CONTENT, no_args_is_help=True)
app.command(rich_help_panel=_CONTENT)(skill)
app.command(hidden=True)(reindex)
