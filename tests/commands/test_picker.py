import threading

import pytest
from prompt_toolkit.application import create_app_session
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput

from charlie.commands import targeting
from charlie.core.config import Config


@pytest.fixture()
def keyboard(monkeypatch):
    monkeypatch.setattr(targeting, "is_interactive", lambda: True)
    with create_pipe_input() as pipe, create_app_session(input=pipe, output=DummyOutput()):
        yield pipe


def _type(pipe, *keys):
    # A prompt drops keys that arrive before it is on screen, so space them out as a person would.
    for position, text in enumerate(keys, start=1):
        timer = threading.Timer(0.5 * position, pipe.send_text, [text])
        timer.daemon = True
        timer.start()


def test_leaving_out_the_name_searches_then_picks(keyboard):
    _type(keyboard, "subj\r", "\r")
    target = targeting.resolve_target(None, None, Config().db_path, "show")
    assert target.key == "field:incident_emailsubject"


def test_ambiguous_name_can_be_picked(keyboard):
    _type(keyboard, "\r")
    target = targeting.resolve_target("send-mail", None, Config().db_path, "show")
    assert target.key == "integration-command:EWS v2/send-mail"


def test_typo_offers_the_close_match(keyboard):
    _type(keyboard, "\r")
    target = targeting.resolve_target("ParseEmailFile", None, Config().db_path, "show")
    assert target.key == "automation:ParseEmailFiles"
