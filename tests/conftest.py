import pytest
from content_fixture import build_content_repo

from charlie.graph.builder import build_index


@pytest.fixture()
def content_repo(tmp_path):
    return build_content_repo(tmp_path / "content")


@pytest.fixture()
def content_index(content_repo, tmp_path):
    db_path = tmp_path / "index.db"
    stats = build_index(content_repo, db_path)
    return db_path, stats
