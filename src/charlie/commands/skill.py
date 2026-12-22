from __future__ import annotations

from importlib.resources import files
from pathlib import Path
from typing import Annotated

import typer
from rich.markup import escape

from ..core.config import find_content_root
from ..utils.console import fail, out

_CLAUDE_DIR = ".claude"
_SHARED_DIR = ".agents"


def skill(
    user: Annotated[
        bool, typer.Option("--user", help="Install for all your projects instead of the current repo")
    ] = False,
    agents: Annotated[
        bool, typer.Option("--agents", help="Install to .agents/skills, which Codex, Cursor and others read")
    ] = False,
) -> None:
    """Teach an AI coding agent such as Claude Code to use charlie.

    Example: charlie skill --user
    """
    base = Path.home() if user else find_content_root(Path.cwd())
    destination = base / (_SHARED_DIR if agents else _CLAUDE_DIR) / "skills" / "charlie" / "SKILL.md"
    content = (files("charlie") / "skill" / "SKILL.md").read_text(encoding="utf-8")
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(content, encoding="utf-8")
    except OSError as exc:
        fail(f"could not write the skill: {escape(str(exc))}")
    out.print(f"[green]✓[/green] Skill written to {escape(str(destination))}")
    out.print("Start a new agent session to pick it up. Run this again after upgrading charlie.")
