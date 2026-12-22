from __future__ import annotations

import os
import shlex
from typing import Annotated

import typer

from ..core.config import Config
from ..core.models import ComponentType
from ..core.vocabulary import parse_type, type_flag

_MAX_COMPLETIONS = 50


def _parse_type(value: str) -> str:
    parsed = parse_type(value)
    if parsed is None:
        raise typer.BadParameter(  # noqa: TRY003
            f"'{value}' is not a component type. Use one of: {', '.join(map(type_flag, ComponentType))}."
        )
    # Typer turns the string into the enum afterwards. It would silently drop an enum returned from here.
    return parsed.value


def complete_type(incomplete: str) -> list[str]:
    return [flag for flag in map(type_flag, ComponentType) if flag.startswith(incomplete.casefold())]


def complete_name(incomplete: str) -> list[str]:
    from ..graph.store import list_targets

    prefix = incomplete.casefold()
    try:
        targets = list_targets(Config().db_path)
    except Exception:
        # A missing or outdated index must not spill a traceback into the prompt.
        return []
    names = {t.xsoar_id if t.type == ComponentType.INTEGRATION_COMMAND else t.name for t in targets}
    matches = sorted(n for n in names if n.casefold().startswith(prefix))[:_MAX_COMPLETIONS]
    # Bash inserts a completion as is, so a name with spaces has to arrive quoted; zsh and fish quote it themselves.
    return [shlex.quote(n) for n in matches] if os.environ.get("_CHARLIE_COMPLETE") == "complete_bash" else matches


def complete_pack(incomplete: str) -> list[str]:
    from ..graph.store import list_packs

    try:
        packs = list_packs(Config().db_path)
    except Exception:
        return []
    return [p for p in packs if p.casefold().startswith(incomplete.casefold())]


NameArg = Annotated[
    str | None,
    typer.Argument(
        help="Name, id or cliName, in any case. Leave it out to pick one interactively.",
        show_default=False,
        autocompletion=complete_name,
    ),
]
TypeOpt = Annotated[
    ComponentType | None,
    typer.Option(
        "--type",
        "-t",
        metavar="TYPE",
        parser=_parse_type,
        autocompletion=complete_type,
        help="Only consider this type: playbook, script, command, integration, field, layout, incident-type…",
    ),
]
JsonLimitOpt = Annotated[
    int, typer.Option("--limit", min=0, help="With --json, list at most this many components (0 for all)")
]
