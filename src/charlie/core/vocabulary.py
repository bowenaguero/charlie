from __future__ import annotations

from .models import ComponentType

_SINGULAR: dict[ComponentType, str] = {
    ComponentType.PLAYBOOK: "playbook",
    ComponentType.AUTOMATION: "script",
    ComponentType.INTEGRATION_COMMAND: "command",
    ComponentType.INTEGRATION: "integration",
    ComponentType.FIELD: "field",
    ComponentType.LAYOUT: "layout",
    ComponentType.LIST: "list",
    ComponentType.CLASSIFIER: "classifier",
    ComponentType.MAPPER: "mapper",
    ComponentType.INCIDENT_TYPE: "incident type",
    ComponentType.INDICATOR_TYPE: "indicator type",
    ComponentType.GENERIC_FIELD: "generic field",
    ComponentType.GENERIC_TYPE: "generic type",
    ComponentType.DASHBOARD: "dashboard",
    ComponentType.WIDGET: "widget",
    ComponentType.REPORT: "report",
    ComponentType.JOB: "job",
    ComponentType.PREPROCESS_RULE: "pre-process rule",
    ComponentType.TRIGGER: "trigger",
    ComponentType.LAYOUT_RULE: "layout rule",
}


def type_name(component_type: ComponentType, count: int = 1) -> str:
    singular = _SINGULAR[component_type]
    return singular if count == 1 else f"{singular}s"


def type_flag(component_type: ComponentType) -> str:
    return _SINGULAR[component_type].replace(" ", "-")


def parse_type(value: str) -> ComponentType | None:
    return _BY_SPELLING.get(_fold(value)) or _BY_SPELLING.get(_fold(value).removesuffix("s"))


def _fold(value: str) -> str:
    return "".join(ch for ch in value.casefold() if ch.isalnum())


_BY_SPELLING = {_fold(spelling): t for t, singular in _SINGULAR.items() for spelling in (t.value, singular)}
