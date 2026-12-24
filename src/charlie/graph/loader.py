from __future__ import annotations

import glob
import hashlib
import json
import logging
import os
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from ..core.models import ComponentType

log = logging.getLogger(__name__)

_YAML_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)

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
    "IndicatorTypes": ComponentType.INDICATOR_TYPE,
    "GenericFields": ComponentType.GENERIC_FIELD,
    "GenericTypes": ComponentType.GENERIC_TYPE,
    "Dashboards": ComponentType.DASHBOARD,
    "Widgets": ComponentType.WIDGET,
    "Reports": ComponentType.REPORT,
    "Jobs": ComponentType.JOB,
    "PreProcessRules": ComponentType.PREPROCESS_RULE,
    "Triggers": ComponentType.TRIGGER,
    "LayoutRules": ComponentType.LAYOUT_RULE,
}

_PREFIX_TO_TYPE: dict[str, ComponentType] = {
    "playbook": ComponentType.PLAYBOOK,
    "automation": ComponentType.AUTOMATION,
    "script": ComponentType.AUTOMATION,
    "integration": ComponentType.INTEGRATION,
    "layoutscontainer": ComponentType.LAYOUT,
    "layout": ComponentType.LAYOUT,
    "list": ComponentType.LIST,
    "classifier": ComponentType.CLASSIFIER,
    "mapper": ComponentType.MAPPER,
    "incidenttype": ComponentType.INCIDENT_TYPE,
    "incidentfield": ComponentType.FIELD,
    "indicatorfield": ComponentType.FIELD,
    "indicatortype": ComponentType.INDICATOR_TYPE,
    "reputation": ComponentType.INDICATOR_TYPE,
    "genericfield": ComponentType.GENERIC_FIELD,
    "generictype": ComponentType.GENERIC_TYPE,
    "dashboard": ComponentType.DASHBOARD,
    "widget": ComponentType.WIDGET,
    "report": ComponentType.REPORT,
    "job": ComponentType.JOB,
    "preprocessrule": ComponentType.PREPROCESS_RULE,
    "preprocessingrule": ComponentType.PREPROCESS_RULE,
    "trigger": ComponentType.TRIGGER,
    "layoutrule": ComponentType.LAYOUT_RULE,
}

# Test playbooks and docs reference everything they test or describe; indexing them hides real usage.
_SKIP_DIRS = frozenset({".git", "TestPlaybooks", "ReleaseNotes", "doc_files", "doc_imgs", "test_data", "node_modules"})
_CONTENT_SUFFIXES = frozenset({".yml", ".yaml", ".json"})
_CODE_SUFFIXES = (".py", ".js", ".ps1")
_TRACKED_SUFFIXES = (*sorted(_CONTENT_SUFFIXES), *_CODE_SUFFIXES)
# demisto-sdk keeps the text of a list in a file such as MyList_data.txt, beside the JSON that defines it.
_LIST_DATA = "_data."
_MAPPER_KINDS = frozenset({"mapping-incoming", "mapping-outgoing", "mapping"})


@dataclass(frozen=True)
class ContentFile:
    path: Path
    type: ComponentType
    data: dict[str, Any]
    pack: str
    code: str = ""


@dataclass(frozen=True)
class Candidate:
    path: Path
    type: ComponentType
    pack: str


class UnreadableFileError(Exception):
    pass


def find_candidates(root: Path) -> list[Candidate]:
    found: list[Candidate] = []
    for entry in _walk(str(root)):
        path = Path(entry.path)
        if path.suffix not in _CONTENT_SUFFIXES or _is_list_data(path):
            continue
        component_type = _type_from_path(path, root)
        if component_type is not None:
            found.append(Candidate(path, component_type, _pack_of(path, root)))
    return found


def _is_list_data(path: Path) -> bool:
    stem, marker, _ = path.name.rpartition(_LIST_DATA)
    return bool(marker) and path.with_name(f"{stem}.json").exists()


def fingerprint(root: Path) -> str:
    entries = []
    for entry in _walk(str(root)):
        stat = entry.stat()
        entries.append(f"{entry.path}\0{stat.st_mtime_ns}\0{stat.st_size}")
    return hashlib.blake2b("\n".join(sorted(entries)).encode("utf-8", "surrogateescape"), digest_size=16).hexdigest()


def load_content(candidate: Candidate) -> ContentFile | None:
    data = _load(candidate.path)
    if not isinstance(data, dict):
        return None
    component_type = _refine_type(candidate.type, data)
    if component_type is None:
        return None
    code = _code_for(candidate.path, component_type, data)
    return ContentFile(path=candidate.path, type=component_type, data=data, pack=candidate.pack, code=code)


def _walk(directory: str) -> Iterator[os.DirEntry[str]]:
    with os.scandir(directory) as entries:
        for entry in entries:
            if entry.is_dir():
                if entry.name not in _SKIP_DIRS and not entry.name.startswith(".") and not entry.is_symlink():
                    yield from _walk(entry.path)
            elif (entry.name.endswith(_TRACKED_SUFFIXES) or _LIST_DATA in entry.name) and entry.is_file():
                yield entry


def _type_from_path(path: Path, root: Path) -> ComponentType | None:
    # Folders above the root say nothing about its content, but the root itself may be a Playbooks/ folder.
    for part in reversed((root.name, *path.relative_to(root).parts[:-1])):
        if part in _DIR_TO_TYPE:
            return _DIR_TO_TYPE[part]
    stem = path.stem.lower()
    for prefix, component_type in _PREFIX_TO_TYPE.items():
        if stem.startswith((f"{prefix}-", f"{prefix}_")):
            return component_type
    return None


def _load(path: Path) -> Any:
    try:
        text = path.read_text(encoding="utf-8")
        return json.loads(text) if path.suffix == ".json" else yaml.load(text, Loader=_YAML_LOADER)  # noqa: S506
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, yaml.YAMLError) as exc:
        log.debug("skipping unreadable file %s: %s", path, exc)
        raise UnreadableFileError(str(exc)) from exc


def _refine_type(component_type: ComponentType, data: dict[str, Any]) -> ComponentType | None:
    match component_type:
        case ComponentType.PLAYBOOK:
            return component_type if isinstance(data.get("tasks"), dict) else None
        case ComponentType.CLASSIFIER | ComponentType.MAPPER:
            return ComponentType.MAPPER if data.get("type") in _MAPPER_KINDS else ComponentType.CLASSIFIER
        case ComponentType.FIELD | ComponentType.GENERIC_FIELD:
            return component_type if data.get("cliName") else None
        case ComponentType.AUTOMATION:
            return component_type if "script" in data and data.get("name") else None
        case ComponentType.INTEGRATION:
            return component_type if isinstance(data.get("script"), dict) else None
        case ComponentType.LAYOUT:
            return component_type if any(k in data for k in ("detailsV2", "layout", "group")) else None
    return component_type if any(data.get(key) for key in ("id", "name", "trigger_id", "rule_id")) else None


def _code_for(path: Path, component_type: ComponentType, data: dict[str, Any]) -> str:
    if component_type == ComponentType.LIST:
        return _list_data(path, data)
    if component_type not in (ComponentType.AUTOMATION, ComponentType.INTEGRATION):
        return ""
    script = data.get("script")
    inline = script.get("script") if isinstance(script, dict) else script
    if isinstance(inline, str) and inline.strip() and inline.strip() != "-":
        return inline
    # Split-format content keeps the code next to the YAML with the same stem.
    for suffix in _CODE_SUFFIXES:
        sibling = path.with_suffix(suffix)
        if sibling.exists():
            try:
                return sibling.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                log.debug("could not read code file %s", sibling)
    return ""


def _list_data(path: Path, data: dict[str, Any]) -> str:
    if data.get("data") not in (None, "", "-"):
        return ""
    for sibling in sorted(path.parent.glob(f"{glob.escape(path.stem)}{_LIST_DATA}*")):
        try:
            return sibling.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            log.debug("could not read list data %s", sibling)
    return ""


def _pack_of(path: Path, root: Path) -> str:
    parts = path.relative_to(root).parts if path.is_relative_to(root) else path.parts
    if "Packs" in parts:
        index = parts.index("Packs")
        if index + 1 < len(parts) - 1:
            return parts[index + 1]
    return parts[0] if len(parts) > 1 else ""
