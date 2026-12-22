import pytest
from git_repo import commit_all, git, init_repo

from charlie.graph.builder import build_index
from charlie.services.changes import BadRevisionError, GitError, change_impact


@pytest.fixture()
def repo(content_repo):
    root = content_repo.parent
    init_repo(root)
    return root


def _reindex(content_repo, tmp_path):
    db_path = tmp_path / "diff.db"
    build_index(content_repo, db_path)
    return db_path


def test_code_change_maps_to_its_script(repo, content_repo, tmp_path):
    script_dir = content_repo / "Phishing" / "Scripts" / "ParseEmailFiles"
    (script_dir / "ParseEmailFiles.py").write_text("print('changed')\n")
    db_path = _reindex(content_repo, tmp_path)

    impact = change_impact(db_path, "HEAD")
    assert [c.target.name for c in impact.components] == ["ParseEmailFiles"]
    dependents = {r.target.name for r in impact.components[0].dependents}
    assert {"Phishing - Generic", "Phishing"} <= dependents
    assert {r.target.name for r in impact.affected} == dependents


def test_docs_beside_a_script_are_not_a_change(repo, content_repo, tmp_path):
    (content_repo / "Phishing" / "Scripts" / "ParseEmailFiles" / "README.md").write_text("docs\n")
    (repo / "notes.txt").write_text("hello\n")
    git(repo, "add", "-A")
    db_path = _reindex(content_repo, tmp_path)

    impact = change_impact(db_path, "HEAD")
    assert impact.components == []
    assert len(impact.unmatched) == 2


def test_compares_two_revisions_from_the_merge_base(repo, content_repo, tmp_path):
    git(repo, "checkout", "-q", "-b", "feature")
    playbook = content_repo / "Phishing" / "Playbooks" / "playbook-Enrich_Indicators.yml"
    playbook.write_text(playbook.read_text() + "\n# tweak\n")
    (content_repo / "Phishing" / "Lists" / "BlockedDomains" / "BlockedDomains.json").unlink()
    commit_all(repo, "feature")
    db_path = _reindex(content_repo, tmp_path)

    impact = change_impact(db_path, "main", "feature")
    assert [c.target.name for c in impact.components] == ["Enrich Indicators"]
    assert [p.name for p in impact.deleted] == ["BlockedDomains.json"]


def test_rejects_option_like_revisions(repo, content_index):
    db_path, _ = content_index
    with pytest.raises(BadRevisionError):
        change_impact(db_path, "--output=/tmp/x")


def test_unknown_revision_is_a_git_error(repo, content_index):
    db_path, _ = content_index
    with pytest.raises(GitError):
        change_impact(db_path, "no-such-branch")


def test_outside_a_git_repo_is_a_git_error(content_index):
    db_path, _ = content_index
    with pytest.raises(GitError):
        change_impact(db_path, "HEAD")
