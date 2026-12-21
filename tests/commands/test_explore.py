import json

from typer.testing import CliRunner

from charlie.charlie import app
from charlie.core.config import Config

runner = CliRunner()


def _invoke(*args):
    return runner.invoke(app, list(args), terminal_width=200)


def test_impact_summarises_then_shows_the_chain():
    result = _invoke("impact", "Gmail|||url")
    assert result.exit_code == 0, result.output
    assert "3 components depend on Gmail|||url" in result.output
    assert "Reaches 1 incident type: Phishing." in result.output
    assert result.output.index("Enrich Indicators") < result.output.index("Phishing - Generic")


def test_impact_json():
    result = _invoke("impact", "Gmail|||url", "--json")
    payload = json.loads(result.output)
    assert payload["direction"] == "dependents"
    assert payload["counts"] == {"playbook": 2, "incidenttype": 1}
    by_key = {r["key"]: r for r in payload["results"]}
    assert by_key["playbook:phishing-generic-id"]["via"] == "playbook:enrich-id"


def test_impact_depth_limit():
    payload = json.loads(_invoke("impact", "Gmail|||url", "--depth", "1", "--json").output)
    assert [r["key"] for r in payload["results"]] == ["playbook:enrich-id"]


def test_impact_of_incident_type_includes_classifiers():
    result = _invoke("impact", "Phishing", "--type", "incidenttype")
    assert result.exit_code == 0
    assert "classifier" in result.output


def test_uses_lists_dependencies():
    payload = json.loads(_invoke("uses", "Enrich Indicators", "--json").output)
    assert payload["direction"] == "dependencies"
    assert {r["key"] for r in payload["results"]} == {
        "integration-command:Gmail/url",
        "integration:Gmail",
        "classifier:Gmail - Classifier",
        "mapper:Gmail-mapper",
        "field:incident_emailsubject",
    }


def test_ambiguous_name_suggests_the_same_command():
    result = _invoke("impact", "send-mail")
    assert result.exit_code == 1
    assert 'charlie impact "Gmail|||send-mail" --type integration-command' in result.output


def test_show_component():
    result = _invoke("show", "emailsubject")
    assert result.exit_code == 0, result.output
    assert "incident_emailsubject" in result.output
    assert "Used by (3)" in result.output
    assert "reads field" in result.output


def test_show_builtin_reference():
    result = _invoke("show", "Builtin|||setIncident")
    assert result.exit_code == 0, result.output
    assert "Not defined in this repo" in result.output


def test_show_json():
    payload = json.loads(_invoke("show", "Enrich Indicators", "--json").output)
    assert payload["key"] == "playbook:enrich-id"
    assert [u["key"] for u in payload["used_by"]] == ["playbook:phishing-generic-id"]


def test_index_a_local_folder(content_repo):
    (content_repo.parent / "index.db").unlink()
    result = _invoke("index", str(content_repo))
    assert result.exit_code == 0, result.output
    assert Config().repo_local_path == content_repo
    assert _invoke("show", "Enrich Indicators").exit_code == 0


def test_index_rejects_missing_folder(tmp_path):
    assert _invoke("index", str(tmp_path / "nope")).exit_code == 2


def test_show_prints_file_relative_to_indexed_root():
    result = _invoke("show", "Enrich Indicators")
    assert "file:    Phishing/Playbooks/playbook-Enrich_Indicators.yml" in result.output
