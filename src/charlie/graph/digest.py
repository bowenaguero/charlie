from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from ..core.models import ComponentType
from .loader import ContentFile

_UUID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.IGNORECASE)

# Bookkeeping the server rewrites on every save or import. It says nothing about what the component does.
_BOOKKEEPING = frozenset({
    "id",
    "version",
    "modified",
    "sortValues",
    "cacheVersn",
    "commitMessage",
    "shouldCommit",
    "shouldPublish",
    "syncHash",
    "primaryTerm",
    "sequenceNumber",
    "vcShouldIgnore",
    "vcShouldKeepItemLegacyProdMachine",
})
# Names the same playbook by id in one export and by name in another, so it is compared as a link instead.
_PLAYBOOK_REFS = frozenset({"playbookId", "playbookName"})
# Where the boxes are drawn on the playbook canvas.
_CANVAS = frozenset({"view"})


def content_digest(content: ContentFile) -> str:
    """A hash that is equal for two copies of a component that do the same thing."""
    data = {key: value for key, value in content.data.items() if key not in _BOOKKEEPING}
    if isinstance(data.get("commonfields"), dict):
        data["commonfields"] = {k: v for k, v in data["commonfields"].items() if k not in _BOOKKEEPING}
    code = content.code
    if content.type == ComponentType.AUTOMATION:
        data.pop("script", None)
    elif content.type == ComponentType.INTEGRATION:
        data["script"] = {key: value for key, value in data["script"].items() if key != "script"}
    elif content.type == ComponentType.PLAYBOOK:
        data.pop("view", None)
        data["tasks"] = {str(task_id): _task(entry) for task_id, entry in data["tasks"].items()}
    elif content.type == ComponentType.LIST:
        code = _list_text(code or data.get("data"))
        data.pop("data", None)
    # Unquoted YAML dates and numeric keys have no JSON form of their own.
    text = json.dumps(_normalize(data), sort_keys=True, default=str)
    lines = "\n".join(line.rstrip() for line in code.strip().splitlines())
    return hashlib.blake2b(f"{text}\0{lines}".encode("utf-8", "surrogateescape"), digest_size=16).hexdigest()


def _task(entry: Any) -> Any:
    if not isinstance(entry, dict):
        return entry
    kept = {key: value for key, value in entry.items() if key not in _CANVAS}
    if isinstance(kept.get("task"), dict):
        kept["task"] = {key: value for key, value in kept["task"].items() if key not in _BOOKKEEPING}
    return kept


def _normalize(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            str(key): _normalize(item)
            for key, item in value.items()
            if key not in _PLAYBOOK_REFS and not _is_generated_id(item)
        }
    if isinstance(value, list):
        return [_normalize(item) for item in value if not _is_generated_id(item)]
    return value


def _is_generated_id(value: Any) -> bool:
    # These differ between servers even when nothing else does.
    return isinstance(value, str) and _UUID.fullmatch(value) is not None


def _list_text(data: Any) -> str:
    if not isinstance(data, str):
        return json.dumps(data, sort_keys=True, default=str)
    try:
        return json.dumps(json.loads(data), sort_keys=True)
    except ValueError:
        return data
