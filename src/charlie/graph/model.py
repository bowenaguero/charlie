from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from ..core.models import ComponentType

# Commands and scripts can be called by the same name, so a call is resolved against both.
CALLABLE_TYPES = (ComponentType.AUTOMATION, ComponentType.INTEGRATION_COMMAND)


class Relation(str, Enum):
    RUNS_PLAYBOOK = "runs_playbook"
    RUNS_SCRIPT = "runs_script"
    RUNS_COMMAND = "runs_command"
    CALLS = "calls"
    USES_INTEGRATION = "uses_integration"
    PROVIDED_BY = "provided_by"
    READS_FIELD = "reads_field"
    WRITES_FIELD = "writes_field"
    SHOWS_FIELD = "shows_field"
    MAPS_FIELD = "maps_field"
    USES_LIST = "uses_list"
    USES_LAYOUT = "uses_layout"
    DEFAULT_PLAYBOOK = "default_playbook"
    CLASSIFIES_TO = "classifies_to"
    MAPS_TYPE = "maps_type"
    USES_CLASSIFIER = "uses_classifier"
    USES_MAPPER = "uses_mapper"
    ASSOCIATED_WITH = "associated_with"
    USES_WIDGET = "uses_widget"
    QUERIES_FIELD = "queries_field"
    QUERIES_TYPE = "queries_type"
    CREATES_TYPE = "creates_type"


@dataclass(frozen=True)
class Node:
    key: str
    type: ComponentType
    xsoar_id: str
    name: str
    file: Path
    pack: str
    aliases: frozenset[str] = field(default_factory=frozenset)
    # Empty for the commands of an integration, which change with the integration.
    digest: str = ""


@dataclass(frozen=True)
class Edge:
    source_key: str
    relation: Relation
    target_types: tuple[ComponentType, ...]
    target_ref: str
    location: str = ""
    context: str = ""
    builtin: bool = False
    alt_ref: str = ""
    # Guessed from free text such as a search query: kept only when it matches a known component.
    tentative: bool = False


def node_key(component_type: ComponentType, identity: str) -> str:
    return f"{component_type.value}:{identity}"


@dataclass
class Extraction:
    nodes: list[Node] = field(default_factory=list)
    edges: list[Edge] = field(default_factory=list)


def make_node(
    component_type: ComponentType,
    xsoar_id: str,
    name: str,
    file: Path,
    pack: str,
    aliases: tuple[str, ...] = (),
) -> Node:
    identity = xsoar_id or name
    return Node(
        key=node_key(component_type, identity),
        type=component_type,
        xsoar_id=identity,
        name=name or identity,
        file=file,
        pack=pack,
        aliases=frozenset(a for a in (identity, name, *aliases) if a),
    )
