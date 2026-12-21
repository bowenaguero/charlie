from __future__ import annotations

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
}

# Test playbooks and docs reference everything they test or describe; indexing them hides real usage.
_SKIP_DIRS = frozenset({".git", "TestPlaybooks", "ReleaseNotes", "doc_files", "doc_imgs", "test_data", "node_modules"})
_CONTENT_SUFFIXES = frozenset({".yml", ".yaml", ".json"})
_CODE_SUFFIXES = (".py", ".js", ".ps1")
_MAPPER_KINDS = frozenset({"mapping-incoming", "mapping-outgoing", "mapping"})


@dataclass(frozen=True)
class ContentFile:
    path: Path
    type: ComponentType
    data: dict[str, Any]
    pack: str
    code: str = ""


def iter_content(root: Path) -> Iterator[ContentFile]:
    for path in _walk(root):
        component_type = _type_from_path(path)
        if component_type is None:
            continue
        data = _load(path)
        if data is None:
            continue
        component_type = _refine_type(component_type, data)
        if component_type is None:
            continue
        code = _code_for(path, component_type, data)
        yield ContentFile(path=path, type=component_type, data=data, pack=_pack_of(path, root), code=code)


def _walk(root: Path) -> Iterator[Path]:
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
        for filename in filenames:
            path = Path(dirpath) / filename
            if path.suffix in _CONTENT_SUFFIXES:
                yield path


def _type_from_path(path: Path) -> ComponentType | None:
    for part in reversed(path.parts[:-1]):
        if part in _DIR_TO_TYPE:
            return _DIR_TO_TYPE[part]
    stem = path.stem.lower()
    for prefix, component_type in _PREFIX_TO_TYPE.items():
        if stem.startswith((f"{prefix}-", f"{prefix}_")):
            return component_type
    return None


def _load(path: Path) -> dict[str, Any] | None:
    try:
        text = path.read_text(encoding="utf-8")
        data = json.loads(text) if path.suffix == ".json" else yaml.load(text, Loader=_YAML_LOADER)  # noqa: S506
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, yaml.YAMLError) as exc:
        log.debug("skipping unreadable file %s: %s", path, exc)
        return None
    return data if isinstance(data, dict) else None


def _refine_type(component_type: ComponentType, data: dict[str, Any]) -> ComponentType | None:
    match component_type:
        case ComponentType.PLAYBOOK:
            return component_type if isinstance(data.get("tasks"), dict) else None
        case ComponentType.CLASSIFIER | ComponentType.MAPPER:
            return ComponentType.MAPPER if data.get("type") in _MAPPER_KINDS else ComponentType.CLASSIFIER
        case ComponentType.FIELD:
            return component_type if data.get("cliName") else None
        case ComponentType.AUTOMATION:
            return component_type if "script" in data and data.get("name") else None
        case ComponentType.INTEGRATION:
            return component_type if isinstance(data.get("script"), dict) else None
        case ComponentType.LAYOUT:
            return component_type if any(k in data for k in ("detailsV2", "layout", "group")) else None
    return component_type if data.get("id") or data.get("name") else None


def _code_for(path: Path, component_type: ComponentType, data: dict[str, Any]) -> str:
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


def _pack_of(path: Path, root: Path) -> str:
    parts = path.relative_to(root).parts if path.is_relative_to(root) else path.parts
    if "Packs" in parts:
        index = parts.index("Packs")
        if index + 1 < len(parts) - 1:
            return parts[index + 1]
    return parts[0] if len(parts) > 1 else ""
