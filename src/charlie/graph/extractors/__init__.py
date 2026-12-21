from __future__ import annotations

from collections.abc import Callable

from ...core.models import ComponentType
from ..loader import ContentFile
from ..model import Extraction
from . import classifier, field, incident_type, integration, layout, lists, playbook, script

_EXTRACTORS: dict[ComponentType, Callable[[ContentFile], Extraction]] = {
    ComponentType.PLAYBOOK: playbook.extract,
    ComponentType.AUTOMATION: script.extract,
    ComponentType.INTEGRATION: integration.extract,
    ComponentType.FIELD: field.extract,
    ComponentType.LAYOUT: layout.extract,
    ComponentType.INCIDENT_TYPE: incident_type.extract,
    ComponentType.CLASSIFIER: classifier.extract_classifier,
    ComponentType.MAPPER: classifier.extract_mapper,
    ComponentType.LIST: lists.extract,
}


def extract(source: ContentFile) -> Extraction:
    extractor = _EXTRACTORS.get(source.type)
    return extractor(source) if extractor else Extraction()
