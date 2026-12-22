from __future__ import annotations

import sys
from typing import NoReturn

import typer
from rich.console import Console


def _make_console(stderr: bool) -> Console:
    stream = sys.stderr if stderr else sys.stdout
    # Wrapping piped output would split names across lines and break grep.
    return Console(stderr=stderr, highlight=False, soft_wrap=not stream.isatty())


out = _make_console(stderr=False)
err = _make_console(stderr=True)


def is_interactive() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def fail(message: str, hint: str = "", code: int = 1) -> NoReturn:
    err.print(f"[red]error:[/red] {message}")
    if hint:
        err.print(hint)
    raise typer.Exit(code)
