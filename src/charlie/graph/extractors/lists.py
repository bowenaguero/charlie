from __future__ import annotations

from ...core.models import ComponentType
from ..loader import ContentFile
from ..model import Extraction, make_node
from .common import text


def extract(source: ContentFile) -> Extraction:
    data = source.data
    node = make_node(ComponentType.LIST, text(data.get("id")), text(data.get("name")), source.path, source.pack)
    return Extraction(nodes=[node])
