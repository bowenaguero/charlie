from io import StringIO

from rich.console import Console

from charlie.core.models import ComponentType
from charlie.graph.model import Relation
from charlie.graph.store import Reach, Target
from charlie.utils.report import render_walk


def _reach(number, depth=1, via=None):
    key = f"playbook:P{number}"
    return Reach(Target(f"P{number}", ComponentType.PLAYBOOK, key), depth, via, Relation.RUNS_SCRIPT)


def _render(reaches, full):
    stream = StringIO()
    console = Console(file=stream, width=200)
    render_walk(console, Target("Print", ComponentType.AUTOMATION, "automation:Print"), reaches, True, full=full)
    return stream.getvalue()


def test_long_trees_are_shortened_but_the_count_is_exact():
    reaches = [_reach(n) for n in range(100)]
    text = _render(reaches, full=False)
    assert "100 components depend on Print" in text
    assert "… 92 more playbooks" in text
    assert "92 more not shown" in text


def test_full_trees_show_everything():
    text = _render([_reach(n) for n in range(100)], full=True)
    assert "P99" in text
    assert "not shown" not in text


def test_hidden_count_includes_what_sits_below_a_hidden_line():
    reaches = [*(_reach(n) for n in range(60)), _reach(99, depth=2, via="playbook:P9")]
    assert "53 more not shown" in _render(reaches, full=False)


def test_trees_that_fit_the_screen_are_never_shortened():
    assert "not shown" not in _render([_reach(n) for n in range(20)], full=False)
