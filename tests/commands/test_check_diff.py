import json

from content_fixture import _write
from git_repo import init_repo
from typer.testing import CliRunner

from charlie.charlie import app
from charlie.graph.builder import build_index

runner = CliRunner()


def _invoke(*args):
    return runner.invoke(app, list(args), terminal_width=200)


def _break(content_repo):
    _write(
        content_repo / "Phishing" / "Scripts" / "Caller" / "Caller.yml",
        "commonfields:\n  id: Caller\nname: Caller\ntype: python\ndependson:\n  must:\n  - GoneScript\nscript: ''\n",
    )
    build_index(content_repo, content_repo.parent / "index.db")


def test_check_clean_repo_passes_strict():
    result = _invoke("check", "--strict")
    assert result.exit_code == 0, result.output
    assert "No problems found." in result.output


def test_check_reports_missing_and_fails_strict(content_repo):
    _break(content_repo)
    result = _invoke("check", "--strict")
    assert result.exit_code == 1
    assert "GoneScript" in result.output
    assert "used by Caller" in result.output


def test_check_json(content_repo):
    _break(content_repo)
    payload = json.loads(_invoke("check", "--json").output)
    assert payload["missing"][0]["name"] == "GoneScript"
    assert payload["missing"][0]["referenced_by"][0]["name"] == "Caller"
    assert "Caller" in {u["name"] for u in payload["unreferenced"]}


def test_diff_text_and_markdown(content_repo):
    init_repo(content_repo.parent)
    (content_repo / "Phishing" / "Scripts" / "ParseEmailFiles" / "ParseEmailFiles.py").write_text("x = 1\n")
    build_index(content_repo, content_repo.parent / "index.db")

    text = _invoke("diff", "HEAD")
    assert text.exit_code == 0, text.output
    assert "1 component changed between HEAD and the working tree" in text.output
    assert "Reaches Phishing" in text.output

    markdown = _invoke("diff", "HEAD", "--output", "markdown").output
    assert "| ParseEmailFiles | script |" in markdown


def test_diff_outside_git_explains_the_error():
    result = _invoke("diff", "main")
    assert result.exit_code == 1
    assert "error:" in result.output


def test_check_rejects_an_unknown_pack():
    result = _invoke("check", "--pack", "Phishin")
    assert result.exit_code == 1
    assert "Did you mean: Phishing" in result.stderr


def test_diff_json_shorthand(content_repo):
    init_repo(content_repo.parent)
    assert json.loads(_invoke("diff", "HEAD", "--json").stdout)["changed"] == []
