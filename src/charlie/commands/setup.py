from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.markup import escape

from ..core.config import DEFAULT_ENVIRONMENT, Config
from ..services.content import ContentError, use_folder, use_git, use_xsoar
from ..utils.console import fail, is_interactive, out
from .index import print_stats, require_no_chosen_environment, switch_to_default

URL_PREFIXES = ("http://", "https://", "ssh://", "git@", "git://", "file://")


def setup(
    source: Annotated[
        str | None,
        typer.Argument(help="A folder, a git URL, or the word xsoar. Leave it out to be asked.", show_default=False),
    ] = None,
    insecure: Annotated[
        bool, typer.Option("--insecure", help="Skip TLS verification when downloading from XSOAR (self-signed)")
    ] = False,
) -> None:
    """Choose where your content comes from, fetch it and index it.

    Examples: charlie setup ~/src/content, charlie setup https://github.com/acme/content.git, charlie setup xsoar
    """
    require_no_chosen_environment()
    cfg = Config(DEFAULT_ENVIRONMENT)
    if source is None:
        source = _ask(cfg)
    source = source.strip()
    try:
        if source == "xsoar":
            stats = use_xsoar(cfg, insecure)
        elif source.startswith(URL_PREFIXES):
            stats = use_git(cfg, source)
        elif Path(source).expanduser().is_dir():
            stats = use_folder(cfg, Path(source).expanduser().resolve())
        else:
            fail(
                f"'{escape(source)}' is not a folder or a git URL.",
                "Give a folder, a URL such as https://github.com/acme/content.git, or the word xsoar.",
            )
    except ContentError as exc:
        fail(f"{escape(str(exc))}.", "Your previous setup, if any, still works.")
    switch_to_default()
    print_stats(stats, cfg)
    print_next_steps()


def print_next_steps() -> None:
    out.print("\nNext:")
    for command, purpose in (
        ("charlie search email", "find a component"),
        ("charlie impact NAME", "see what depends on it"),
        ("charlie uses NAME", "see what it relies on"),
    ):
        out.print(f"  [cyan]{command:<22}[/cyan] {purpose}")


def _ask(cfg: Config) -> str:
    if not is_interactive():
        fail("setup needs a source.", "Give a folder, a git URL, or the word xsoar: charlie setup ~/src/content")
    from InquirerPy import inquirer
    from InquirerPy.base.control import Choice

    kind = inquirer.select(
        message="Where is your XSOAR content?",
        choices=[
            Choice("folder", "In a folder on this computer"),
            Choice("git", "In a git repo that Charlie should clone"),
            Choice("xsoar", "On a live XSOAR server (needs demisto-sdk)"),
        ],
    ).execute()
    if kind == "folder":
        return inquirer.filepath(
            message="Folder:", default=f"{Path.cwd()}/", only_directories=True, validate=_is_folder
        ).execute()
    if kind == "git":
        return inquirer.text(message="Git URL:", default=cfg.get_repo_url() or "", validate=bool).execute()
    return "xsoar"


def _is_folder(value: str) -> bool:
    return Path(value).expanduser().is_dir()
