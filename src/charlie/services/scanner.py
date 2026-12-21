from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path

from ..core.models import ComponentRef, ComponentType, MatchKind, MatchLocation, ScanResult
from ..graph.store import Dependent, Target, direct_dependents

log = logging.getLogger(__name__)

# Directory-name → type (nested / Packs-style repos)
_DIR_TO_TYPE: dict[str, ComponentType] = {
    "Playbooks": ComponentType.PLAYBOOK,
    "Scripts": ComponentType.AUTOMATION,
    "Automations": ComponentType.AUTOMATION,
    "Integrations": ComponentType.INTEGRATION,
    "Layouts": ComponentType.LAYOUT,
    "Lists": ComponentType.LIST,
    "Classifiers": ComponentType.CLASSIFIER,
    "IncidentTypes": ComponentType.INCIDENT_TYPE,
    "IncidentFields": ComponentType.FIELD,
    "IndicatorFields": ComponentType.FIELD,
}

# Filename prefix → type (flat repos where everything lives at root)
_PREFIX_TO_TYPE: dict[str, ComponentType] = {
    "playbook": ComponentType.PLAYBOOK,
    "automation": ComponentType.AUTOMATION,
    "script": ComponentType.AUTOMATION,
    "integration": ComponentType.INTEGRATION,
    "layout": ComponentType.LAYOUT,
    "list": ComponentType.LIST,
    "classifier": ComponentType.CLASSIFIER,
    "incidenttype": ComponentType.INCIDENT_TYPE,
    "incidentfield": ComponentType.FIELD,
    "indicatorfield": ComponentType.FIELD,
}

_TYPE_DIR_NAMES = {
    "Playbooks",
    "Scripts",
    "Automations",
    "Integrations",
    "IncidentFields",
    "IndicatorFields",
    "Layouts",
    "Lists",
    "Classifiers",
    "IncidentTypes",
}

_STEM_PREFIXES = (
    "playbook-",
    "playbook_",
    "script-",
    "script_",
    "automation-",
    "automation_",
    "integration-",
    "integration_",
    "incidentfield-",
    "indicatorfield-",
    "layout-",
    "layout_",
    "list-",
    "list_",
    "classifier-",
    "classifier_",
    "incidenttype-",
    "incidenttype_",
)

# Maps each target type to the source types that can meaningfully reference it.
# Ripgrep hits from sources not in this set are noise (e.g. a list file matching its own name).
_VALID_REF_SOURCES: dict[ComponentType, frozenset[ComponentType]] = {
    ComponentType.PLAYBOOK: frozenset({ComponentType.PLAYBOOK, ComponentType.INCIDENT_TYPE}),
    ComponentType.AUTOMATION: frozenset({ComponentType.PLAYBOOK, ComponentType.AUTOMATION}),
    ComponentType.INTEGRATION_COMMAND: frozenset({ComponentType.PLAYBOOK, ComponentType.AUTOMATION}),
    ComponentType.FIELD: frozenset({ComponentType.PLAYBOOK, ComponentType.LAYOUT}),
    ComponentType.LAYOUT: frozenset({ComponentType.INCIDENT_TYPE}),
    ComponentType.LIST: frozenset({ComponentType.PLAYBOOK, ComponentType.AUTOMATION}),
    ComponentType.CLASSIFIER: frozenset({ComponentType.INTEGRATION}),
    ComponentType.INCIDENT_TYPE: frozenset({ComponentType.CLASSIFIER, ComponentType.FIELD}),
    ComponentType.INTEGRATION: frozenset({ComponentType.PLAYBOOK, ComponentType.AUTOMATION}),
    ComponentType.MAPPER: frozenset({ComponentType.INTEGRATION}),
}


def scan(repo: Path, target: Target, db_path: Path, include_text: bool = False) -> ScanResult:
    result = ScanResult(target=target.name, target_type=target.type)
    result.refs.extend(_ref_from_dependent(d) for d in direct_dependents(db_path, target))
    if not include_text:
        return result

    # Text matches are opt-in: they are noisy and can be huge for short or common names.
    valid_sources = _VALID_REF_SOURCES.get(target.type, frozenset())
    seen_files = {r.location.file for r in result.refs}
    for ref in _scan_ripgrep(repo, target.name):
        if ref.location.file not in seen_files and ref.source_type in valid_sources:
            result.refs.append(ref)
    return result


def _ref_from_dependent(dependent: Dependent) -> ComponentRef:
    return ComponentRef(
        source_name=dependent.source_name,
        source_type=dependent.source_type,
        location=MatchLocation(
            file=dependent.file_path,
            line=0,
            yaml_path=f"{dependent.relation.value} @ {dependent.location}"
            if dependent.location
            else dependent.relation.value,
        ),
        context=dependent.context,
        match_kind=MatchKind.YAML_STRUCTURED,
    )


def _scan_ripgrep(repo: Path, target: str) -> list[ComponentRef]:
    try:
        proc = subprocess.run(
            ["rg", "--json", "--fixed-strings", "--", target, str(repo)],
            capture_output=True,
            text=True,
            timeout=60,
        )
    except FileNotFoundError:
        log.warning("ripgrep (rg) is not installed; skipping text search")
        return []
    except subprocess.TimeoutExpired:
        log.warning("ripgrep timed out after 60s; text search results skipped")
        return []

    refs: list[ComponentRef] = []
    for raw in proc.stdout.splitlines():
        if not raw.strip():
            continue
        try:
            event = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if event.get("type") != "match":
            continue

        data = event["data"]
        path = Path(data["path"]["text"])
        line_num: int = data["line_number"]
        text: str = data["lines"]["text"].rstrip("\n")

        refs.append(
            ComponentRef(
                source_name=_source_name_from_path(path),
                source_type=_source_type_from_path(path),
                location=MatchLocation(file=path, line=line_num),
                context=text.strip(),
                match_kind=MatchKind.RIPGREP_TEXT,
            )
        )

    return refs


def _source_type_from_path(path: Path) -> ComponentType:
    for part in path.parts:
        if part in _DIR_TO_TYPE:
            return _DIR_TO_TYPE[part]
    stem = path.stem.lower()
    for prefix, ct in _PREFIX_TO_TYPE.items():
        if stem.startswith(prefix + "-") or stem.startswith(prefix + "_"):
            return ct
    return ComponentType.PLAYBOOK


def _source_name_from_path(path: Path, yaml_data: dict | None = None) -> str:
    if yaml_data is not None and isinstance(yaml_data.get("name"), str):
        return yaml_data["name"]

    stem = path.stem
    for prefix in _STEM_PREFIXES:
        if stem.lower().startswith(prefix):
            return stem[len(prefix) :]

    parent = path.parent.name
    if parent not in _TYPE_DIR_NAMES:
        return parent

    return stem
