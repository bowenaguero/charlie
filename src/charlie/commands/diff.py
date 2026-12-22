from __future__ import annotations

from enum import Enum
from typing import Annotated

import typer
from rich.markup import escape

from ..core.config import Config
from ..graph.store import file_paths
from ..services.changes import GitError, change_impact
from ..utils.console import fail, out
from ..utils.diff_report import diff_markdown, render_diff
from ..utils.payloads import diff_json
from .options import JsonLimitOpt
from .targeting import fail_as_json, require_index


class DiffFormat(str, Enum):
    TEXT = "text"
    JSON = "json"
    MARKDOWN = "markdown"


def diff(
    base: Annotated[str, typer.Argument(help="Git revision to compare against, such as main or origin/main")],
    head: Annotated[
        str | None,
        typer.Argument(help="Revision to compare; leave out to use the working tree"),
    ] = None,
    depth: Annotated[int, typer.Option("--depth", "-d", min=1, help="How many hops to follow")] = 10,
    output: Annotated[DiffFormat, typer.Option("--output", "-o", help="text, json or markdown")] = DiffFormat.TEXT,
    as_json: Annotated[bool, typer.Option("--json", help="Same as --output json")] = False,
    limit: JsonLimitOpt = 0,
) -> None:
    """What does a git change affect? The components it touches and everything that depends on them.

    Example: charlie diff origin/main --output markdown
    """
    cfg = Config()
    as_json = as_json or output == DiffFormat.JSON
    index = require_index(cfg.db_path, as_json)
    try:
        impact = change_impact(cfg.db_path, base, head, max_depth=depth)
    except GitError as exc:
        hint = "diff compares git revisions, so the indexed folder has to be inside a git repo that has them."
        if as_json:
            fail_as_json("git_error", str(exc), hint)
        fail(f"{escape(str(exc))}.", hint)

    if as_json:
        print(diff_json(impact, index, file_paths(cfg.db_path), limit))
    elif output == DiffFormat.MARKDOWN:
        print(diff_markdown(impact))
    else:
        render_diff(out, impact)
