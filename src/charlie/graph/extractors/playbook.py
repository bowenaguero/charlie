from __future__ import annotations

from typing import Any

from ...core.models import ComponentType
from ..loader import ContentFile
from ..model import Edge, Extraction, Relation, make_node
from .common import data_ref_edge, iter_data_refs, text

BUILTIN_BRAND = "Builtin"

# Server-side commands that exist on every instance without an integration.
BUILTIN_COMMANDS = frozenset({
    "setIncident",
    "setIndicator",
    "setIndicators",
    "setAlert",
    "closeInvestigation",
    "createNewIncident",
    "createNewIndicator",
    "getList",
    "setList",
    "addToList",
    "removeFromList",
    "createList",
    "getIncidents",
    "getIndicator",
    "findIndicators",
    "associateIndicatorToIncident",
    "linkIncidents",
    "investigate",
    "taskComplete",
    "setPlaybook",
    "setOwner",
    "setPlaybookAccordingToType",
    "deleteContext",
    "Set",
    "SetAndHandleEmpty",
    "Print",
    "getEntry",
    "getEntries",
    "getContext",
    "setContext",
    "executeCommandAt",
    "addEntitlement",
    "markAsEvidence",
    "appendIndicatorField",
    "removeIndicatorField",
    "enrichIndicators",
    "expireIndicators",
    "getFilePath",
    "addEntries",
    "getUsers",
    "getUserByUsername",
    "getOwnerSuggestion",
    "getServerConfig",
    "getEntriesByIDs",
    "extractIndicators",
    "createMLModel",
    "getMLModel",
    "deleteMLModel",
    "drawCanvas",
    "evaluateMLModel",
    "scheduleEntry",
    "stopScheduleEntry",
    "send-notification",
    "addTask",
    "associateIndicatorsToAlert",
    "delContext",
    "deleteRelationships",
    "searchRelationships",
    "generateSummaryReport",
    "markAsNote",
    "setSeverity",
    "setTaskDueDate",
    "startTimer",
    "stopTimer",
    "pauseTimer",
    "resetTimer",
    # Generic reputation commands fan out to whichever integrations are enabled.
    "ip",
    "url",
    "domain",
    "file",
    "email",
    "cve",
    "endpoint",
})

_FIELD_SETTERS = frozenset({"setIncident", "setIndicator", "setAlert", "setIndicators"})
_SETTER_NON_FIELD_ARGS = frozenset({
    "id",
    "customFields",
    "addLabels",
    "labels",
    "append",
    "value",
    "type",
    "deleteEmptyField",
    "slaField",
    "replacePlaybook",
    "systems",
    "indicatorsValues",
    "appendTags",
    "appendMultiSelect",
})
_LIST_COMMANDS = frozenset({"getList", "setList", "addToList", "removeFromList", "createList"})
# Keys holding layout, timing or wiring data rather than references.
_SKIPPED_TASK_KEYS = frozenset({"view", "nexttasks", "task", "id", "taskid", "type"})


def extract(source: ContentFile) -> Extraction:
    data = source.data
    node = make_node(ComponentType.PLAYBOOK, text(data.get("id")), text(data.get("name")), source.path, source.pack)
    result = Extraction(nodes=[node])

    tasks = data.get("tasks")
    if isinstance(tasks, dict):
        for task_id, entry in tasks.items():
            if isinstance(entry, dict):
                result.edges.extend(_task_edges(node.key, str(task_id), entry))

    for item in data.get("inputs") or []:
        if isinstance(item, dict):
            location = f"inputs.{text(item.get('key'))}"
            for kind, name, loc in iter_data_refs(item.get("value"), location):
                result.edges.append(data_ref_edge(node.key, kind, name, loc, "playbook input", Relation.READS_FIELD))
    return result


def _task_edges(source_key: str, task_id: str, entry: dict[str, Any]) -> list[Edge]:
    task = entry.get("task")
    task = task if isinstance(task, dict) else {}
    task_name = text(task.get("name"))
    location = f"tasks.{task_id}"
    edges: list[Edge] = []

    if entry.get("type") == "playbook":
        edges.extend(_subplaybook_edges(source_key, task, location, task_name))
    else:
        edges.extend(_script_edges(source_key, entry, task, location, task_name))

    for key, value in entry.items():
        if key in _SKIPPED_TASK_KEYS:
            continue
        for kind, name, loc in iter_data_refs(value, f"{location}.{key}"):
            edges.append(data_ref_edge(source_key, kind, name, loc, task_name, Relation.READS_FIELD))
    return edges


def _subplaybook_edges(source_key: str, task: dict[str, Any], location: str, task_name: str) -> list[Edge]:
    playbook_id = text(task.get("playbookId"))
    playbook_name = text(task.get("playbookName"))
    target = playbook_id or playbook_name
    if not target:
        return []
    return [
        Edge(
            source_key,
            Relation.RUNS_PLAYBOOK,
            (ComponentType.PLAYBOOK,),
            target,
            f"{location}.task.playbookId",
            task_name,
            alt_ref=playbook_name if playbook_name != target else "",
        )
    ]


def _script_edges(
    source_key: str,
    entry: dict[str, Any],
    task: dict[str, Any],
    location: str,
    task_name: str,
) -> list[Edge]:
    script = text(task.get("script")) or text(task.get("scriptName"))
    if not script:
        return []

    brand, _, name = script.rpartition("|||")
    brand = brand or text(task.get("brand"))
    script_location = f"{location}.task.script"
    args = entry.get("scriptarguments")
    args = args if isinstance(args, dict) else {}

    edges = [_call_edge(source_key, brand, name, bool(task.get("iscommand")), script_location, task_name)]
    if brand and brand != BUILTIN_BRAND and task.get("iscommand"):
        edges.append(
            Edge(source_key, Relation.USES_INTEGRATION, (ComponentType.INTEGRATION,), brand, script_location, task_name)
        )
    edges.extend(_setter_edges(source_key, name, args, location, task_name))
    edges.extend(_list_command_edges(source_key, name, args, location, task_name))
    return edges


def _call_edge(source_key: str, brand: str, name: str, is_command: bool, location: str, task_name: str) -> Edge:
    builtin = brand == BUILTIN_BRAND or (not brand and name in BUILTIN_COMMANDS)
    if not is_command:
        return Edge(source_key, Relation.RUNS_SCRIPT, (ComponentType.AUTOMATION,), name, location, task_name, builtin)
    target = f"{brand}|||{name}" if brand else name
    return Edge(
        source_key,
        Relation.RUNS_COMMAND,
        (ComponentType.INTEGRATION_COMMAND,),
        target,
        location,
        task_name,
        builtin=builtin,
    )


def _setter_edges(source_key: str, name: str, args: dict[str, Any], location: str, task_name: str) -> list[Edge]:
    if name not in _FIELD_SETTERS:
        return []
    return [
        data_ref_edge(source_key, "field", key, f"{location}.scriptarguments.{key}", task_name, Relation.WRITES_FIELD)
        for key, value in args.items()
        # Exported tasks list every field the command accepts, with an empty value for those it leaves alone.
        if value and isinstance(key, str) and key not in _SETTER_NON_FIELD_ARGS
    ]


def _list_command_edges(source_key: str, name: str, args: dict[str, Any], location: str, task_name: str) -> list[Edge]:
    if name not in _LIST_COMMANDS:
        return []
    value = args.get("listName")
    list_name = text(value.get("simple")) if isinstance(value, dict) else text(value)
    if not list_name or "${" in list_name:
        return []
    return [
        data_ref_edge(
            source_key, "list", list_name, f"{location}.scriptarguments.listName", task_name, Relation.USES_LIST
        )
    ]
