import json
import shutil

import pytest
import yaml
from content_fixture import build_content_repo
from typer.testing import CliRunner

from charlie.charlie import app
from charlie.core import config as config_module

runner = CliRunner()
UUID = "0f3a1c52-1111-4222-8333-944455566677"


def _invoke(*args):
    return runner.invoke(app, list(args), terminal_width=200)


def _compare(*args):
    result = _invoke("compare", "dev", "prod", *args, "--json")
    assert result.exit_code == 0, result.output
    return json.loads(result.stdout)


def _names(items):
    return [i["name"] for i in items]


@pytest.fixture()
def sides(tmp_path, monkeypatch):
    monkeypatch.setattr(config_module, "_REPO_CLONE_PATH", tmp_path / "data" / "repo")
    dev, prod = (build_content_repo(tmp_path / side) for side in ("dev", "prod"))
    for name, folder in (("dev", dev), ("prod", prod)):
        assert _invoke("env", "add", name, str(folder)).exit_code == 0
    return dev, prod


def _file(packs, defines):
    return next(p for p in sorted(packs.rglob("*.yml")) if yaml.safe_load(p.read_text()).get("name") == defines)


def _edit(path, change):
    data = yaml.safe_load(path.read_text())
    change(data)
    path.write_text(yaml.safe_dump(data))


def _playbook(packs, name, runs=""):
    task = {"id": "1", "type": "playbook", "task": {"name": "t", "playbookName": runs}}
    data = {"id": name, "name": name, "tasks": {"1": task} if runs else {"1": {"id": "1", "type": "title"}}}
    (packs / "Phishing" / "Playbooks" / f"playbook-{name}.yml").write_text(yaml.safe_dump(data))


def test_identical_content(sides):
    result = _invoke("compare", "dev", "prod")
    assert "dev and prod have the same content" in result.output


def test_formatting_ids_and_canvas_positions_are_not_differences(sides):
    def reexport(data):
        data["version"] = 42
        for task in data["tasks"].values():
            task["taskid"] = UUID
            task["view"] = '{"position": {"x": 1}}'
            task["task"]["id"] = UUID
            task["task"]["version"] = 7

    _edit(_file(sides[0], "Phishing - Generic"), reexport)
    payload = _compare()
    assert payload["different"] == payload["only_left"] == payload["only_right"] == []


def test_a_changed_task_is_a_difference(sides):
    _edit(_file(sides[0], "Enrich Indicators"), lambda d: d["tasks"]["1"]["task"].update(name="Renamed task"))
    assert [d["left"]["name"] for d in _compare()["different"]] == ["Enrich Indicators"]


def test_changed_code_is_a_difference(sides):
    code = next(sides[0].rglob("ParseEmailFiles.py"))
    code.write_text(code.read_text() + "\nprint('new')\n")
    assert [d["left"]["name"] for d in _compare()["different"]] == ["ParseEmailFiles"]


def test_a_sub_playbook_with_another_id_is_the_same_playbook(sides):
    dev = sides[0]
    enrich = _file(dev, "Enrich Indicators")
    enrich.write_text(enrich.read_text().replace("enrich-id", UUID))
    caller = _file(dev, "Phishing - Generic")
    caller.write_text(caller.read_text().replace("enrich-id", UUID))
    payload = _compare()
    assert payload["different"] == payload["only_left"] == payload["only_right"] == []


def test_new_component_lists_everything_it_needs(sides):
    dev = sides[0]
    _playbook(dev, "Bottom")
    _playbook(dev, "Middle", runs="Bottom")
    _playbook(dev, "Top", runs="Middle")
    only = {c["name"]: _names(c["needs"]) for c in _compare()["only_left"]}
    assert only == {"Bottom": [], "Middle": ["Bottom"], "Top": ["Bottom", "Middle"]}


def test_changed_link_names_the_new_and_the_old_target(sides):
    _playbook(sides[0], "New Enrichment")
    # The fixture ships this playbook in two files, one per server version.
    for path in sides[0].rglob("*.yml"):
        text = path.read_text().replace("playbookId: enrich-id", "playbookId: New Enrichment")
        path.write_text(text.replace("playbookName: Enrich Indicators", "playbookName: New Enrichment"))
    (difference,) = _compare()["different"]
    assert _names(difference["added"]) == ["New Enrichment"]
    assert _names(difference["removed"]) == ["Enrich Indicators"]
    assert _names(difference["needs"]) == ["New Enrichment"]


def test_deleted_component_shows_who_still_uses_it(sides):
    shutil.rmtree(next(sides[0].rglob("ParseEmailFiles.py")).parent)
    payload = _compare()
    (gone,) = payload["only_right"]
    assert gone["name"] == "ParseEmailFiles"
    assert _names(gone["wanted_by"]) == ["Phishing - Generic"]
    assert payload["different"] == []


def test_a_removed_integration_does_not_make_its_users_different(sides):
    for path in sides[0].rglob("*.yml"):
        if (yaml.safe_load(path.read_text()).get("commonfields") or {}).get("id") == "Gmail":
            path.unlink()
    payload = _compare()
    assert _names(payload["only_right"]) == ["Gmail"]
    assert payload["different"] == []


def test_text_of_a_split_list_is_compared(sides):
    for packs, text in zip(sides, ("a", "b"), strict=True):
        folder = packs / "Phishing" / "Lists" / "Split"
        folder.mkdir(parents=True)
        (folder / "Split.json").write_text('{"id": "Split", "name": "Split", "data": "-"}')
        (folder / "Split_data.txt").write_text(text)
    assert [d["left"]["name"] for d in _compare()["different"]] == ["Split"]
    (sides[0] / "Phishing" / "Lists" / "Split" / "Split_data.txt").write_text("b")
    assert _compare()["different"] == []


def test_filters_and_a_single_component(sides):
    _playbook(sides[0], "Top")
    code = next(sides[0].rglob("ParseEmailFiles.py"))
    code.write_text("print('new')\n")
    assert _compare("--type", "playbook")["different"] == []
    assert _names(_compare("--type", "playbook")["only_left"]) == ["Top"]
    assert _names(_compare("--pack", "phishing")["only_left"]) == ["Top"]
    single = _compare("Top")
    assert (single["only_left_total"], single["different_total"]) == (1, 0)
    assert "enrich indicators is the same" in _invoke("compare", "dev", "prod", "enrich indicators").output
    assert "Top is not the same" in _invoke("compare", "dev", "prod", "Top").output


def test_markdown_and_text(sides):
    _playbook(sides[0], "A|B")
    markdown = _invoke("compare", "dev", "prod", "--output", "markdown").stdout
    assert "| A\\|B | playbook | only in dev |" in markdown
    assert "Only in dev (1)" in _invoke("compare", "dev", "prod").output


def test_unreadable_files_are_mentioned(sides):
    _file(sides[1], "Enrich Indicators").write_text("a: [")
    assert "1 file in prod could not be read" in _invoke("compare", "dev", "prod").stderr


@pytest.mark.parametrize(
    ("args", "code"),
    [(("dev", "staging"), "unknown_environment"), (("dev", "dev"), "same_environment")],
)
def test_errors_as_json(sides, args, code):
    result = _invoke("compare", *args, "--json")
    assert result.exit_code == 1
    assert json.loads(result.stdout)["error"]["code"] == code


def test_unknown_component_and_pack(sides):
    assert "nothing is named" in _invoke("compare", "dev", "prod", "Nope").stderr
    assert _invoke("compare", "dev", "prod", "--pack", "Nope").exit_code == 1


def test_exported_environment_does_not_matter(sides, monkeypatch):
    monkeypatch.setenv("CHARLIE_ENV", "prod")
    assert _compare()["left"]["environment"] == "dev"
    assert _invoke("--env", "prod", "compare", "dev", "prod").exit_code == 2
