import json
import shutil

import pytest
from content_fixture import build_content_repo
from git_repo import init_repo
from typer.testing import CliRunner

from charlie.charlie import app
from charlie.core.config import Config, find_content_root

runner = CliRunner()

ENRICH = "Phishing/Playbooks/playbook-Enrich_Indicators.yml"


def _json(*args, exit_code=0):
    result = runner.invoke(app, [*args, "--json"])
    assert result.exit_code == exit_code, result.output
    return json.loads(result.stdout)


@pytest.fixture()
def other_repo(tmp_path):
    build_content_repo(tmp_path / "other")
    return tmp_path / "other"


def test_walk_payload_is_complete_when_truncated():
    full = _json("impact", "Gmail|||url")
    cut = _json("impact", "Gmail|||url", "--limit", "1")
    assert full["schema_version"] == 1
    assert full["truncated"] is False
    assert cut["truncated"] is True
    assert cut["results"] == full["results"][:1]
    for field in ("total", "counts", "incident_types"):
        assert cut[field] == full[field]
    assert cut["total"] == 3
    assert cut["incident_types"] == ["Phishing"]


def test_results_point_at_files_under_the_root(content_repo):
    payload = _json("impact", "Gmail|||url", "--depth", "1")
    assert payload["index"]["root"] == str(content_repo)
    assert payload["index"]["stale"] is False
    assert payload["results"][0]["file"] == ENRICH
    assert payload["targets"][0]["file"] == "Gmail/Integrations/Gmail/Gmail.yml"


def test_json_output_is_one_line():
    result = runner.invoke(app, ["uses", "Enrich Indicators", "--json"])
    assert len(result.stdout.splitlines()) == 1


def test_show_groups_repeated_references_by_component():
    payload = _json("show", "AllowedDomains")
    pairs = [(link["key"], link["relation"]) for link in payload["used_by"]]
    assert len(pairs) == len(set(pairs)) == payload["used_by_total"]
    assert all(link["locations"] for link in payload["used_by"])


def test_show_marks_undefined_names():
    payload = _json("show", "Builtin|||setIncident")
    assert payload["defined"] is False
    assert payload["file"] is None


def test_ambiguous_name_returns_candidates_that_resolve():
    error = _json("impact", "send-mail", exit_code=1)["error"]
    assert error["code"] == "ambiguous"
    keys = [c["key"] for c in error["candidates"]]
    assert keys == ["integration-command:EWS v2/send-mail", "integration-command:Gmail/send-mail"]
    assert _json("impact", keys[1])["targets"][0]["key"] == keys[1]


def test_all_matches_merges_every_provider_of_a_command():
    payload = _json("impact", "send-mail", "--all-matches")
    assert len(payload["targets"]) == 2
    keys = [r["key"] for r in payload["results"]]
    assert len(keys) == len(set(keys))
    assert "playbook:phishing-generic-id" in keys


def test_uses_reports_undefined_references_at_any_depth(content_repo):
    path = content_repo / ENRICH
    path.write_text(path.read_text().replace("|||url", "|||no-such-command"))
    undefined = _json("uses", "Phishing - Generic")["undefined"]
    assert [u["name"] for u in undefined] == ["no-such-command"]
    assert undefined[0]["referenced_by"][0]["file"] == ENRICH


def test_check_payload_has_totals_when_truncated():
    payload = _json("check", "--limit", "1")
    assert payload["unreferenced_total"] >= len(payload["unreferenced"])
    assert payload["index"]["stale"] is False


def test_diff_payload_lists_changes_once(content_repo):
    init_repo(content_repo.parent)
    path = content_repo / ENRICH
    path.write_text(path.read_text().replace("|||url", "Gmail|||send-mail"))
    payload = _json("diff", "HEAD")
    assert [(c["key"], c["changed_files"], c["total"]) for c in payload["changed"]] == [
        ("playbook:enrich-id", [ENRICH], 2)
    ]
    assert payload["incident_types"] == ["Phishing"]
    assert [r["key"] for r in payload["affected"]] == ["playbook:phishing-generic-id", "incidenttype:Phishing"]


def test_diff_error_is_json():
    assert _json("diff", "main", exit_code=1)["error"]["code"] == "git_error"


def test_unknown_name_returns_suggestions():
    error = _json("show", "ParseEmailFile", exit_code=1)["error"]
    assert error["code"] == "not_found"
    assert error["candidates"][0]["key"] == "automation:ParseEmailFiles"


def test_missing_index_is_a_json_error(content_repo):
    (content_repo.parent / "index.db").unlink()
    assert _json("show", "Gmail", exit_code=1)["error"]["code"] == "no_index"


def test_edits_are_picked_up_without_reindexing(content_repo):
    path = content_repo / ENRICH
    path.write_text(path.read_text().replace("|||url", "Gmail|||send-mail"))
    result = runner.invoke(app, ["impact", "Gmail|||url", "--json"])
    assert json.loads(result.stdout)["total"] == 0
    assert "re-indexing" in result.stderr
    assert "re-indexing" not in runner.invoke(app, ["impact", "Gmail|||url", "--json"]).stderr


def test_outdated_index_is_rebuilt(content_repo):
    (content_repo.parent / "index.db").write_bytes(b"")
    assert _json("show", "Enrich Indicators")["key"] == "playbook:enrich-id"


def test_broken_files_are_listed(content_repo):
    (content_repo / ENRICH).write_text("a: [")
    assert _json("show", "Gmail", "--type", "integration")["index"]["unreadable"] == [ENRICH]


def test_search_payload():
    payload = _json("search", "email", "--limit", "1")
    assert payload["truncated"] is True
    assert payload["total"] > len(payload["results"]) == 1
    assert payload["results"][0]["pack"]
    assert _json("search", "zzz")["results"] == []


def test_unknown_pack_is_a_json_error():
    assert _json("check", "--pack", "Phishin", exit_code=1)["error"]["code"] == "unknown_pack"


def test_deleted_content_still_answers_but_is_marked_stale(content_repo):
    shutil.rmtree(content_repo)
    assert _json("show", "Enrich Indicators")["index"]["stale"] is True


def test_root_needs_no_setup_and_leaves_the_configured_index_alone(content_repo, other_repo):
    (other_repo / "Packs" / ENRICH).unlink()
    before = (content_repo.parent / "index.db").read_bytes()
    payload = _json("--root", str(other_repo / "Packs" / "Gmail"), "show", "playbook:phishing-generic-id")
    assert payload["index"]["root"] == str(other_repo)
    assert "playbook:enrich-id" not in [u["key"] for u in payload["uses"]]
    assert (content_repo.parent / "index.db").read_bytes() == before
    assert _json("show", "Enrich Indicators")["index"]["root"] == str(content_repo)


def test_root_without_content_is_a_json_error(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    assert _json("--root", str(empty), "show", "Gmail", exit_code=1)["error"]["code"] == "no_content"


def test_indexes_of_deleted_roots_are_removed(other_repo, tmp_path):
    second = build_content_repo(tmp_path / "second").parent
    _json("--root", str(other_repo), "show", "Enrich Indicators")
    shutil.rmtree(other_repo)
    _json("--root", str(second), "show", "Enrich Indicators")
    assert [p.name.rsplit("-", 1)[0] for p in Config().root_indexes_dir.glob("*.db")] == ["second"]


def test_root_is_rejected_for_commands_that_choose_content(other_repo):
    assert runner.invoke(app, ["--root", str(other_repo), "setup"]).exit_code == 2


def test_content_root_climbs_to_the_repo(other_repo, tmp_path):
    assert find_content_root(other_repo / "Packs" / "Gmail" / "Integrations") == other_repo
    assert find_content_root(tmp_path / "loose") == tmp_path / "loose"


@pytest.mark.parametrize(("flags", "folder"), [([], ".claude"), (["--agents"], ".agents")])
def test_skill_is_installed_at_the_repo_root(other_repo, monkeypatch, flags, folder):
    monkeypatch.chdir(other_repo / "Packs" / "Gmail")
    result = runner.invoke(app, ["skill", *flags])
    assert result.exit_code == 0, result.output
    text = (other_repo / folder / "skills" / "charlie" / "SKILL.md").read_text()
    assert text.startswith("---\nname: charlie\n")
