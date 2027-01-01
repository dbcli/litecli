from types import SimpleNamespace

import pytest
from prompt_toolkit import PromptSession
from prompt_toolkit.enums import EditingMode
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput

from litecli.key_bindings import cli_bindings


def prompt(keys, mapping="haei", mode=EditingMode.VI, default=""):
    cli = SimpleNamespace(config={"main": {"vi_navigation_keys": mapping}})
    with create_pipe_input() as pipe:
        session = PromptSession(input=pipe, output=DummyOutput(), editing_mode=mode, key_bindings=cli_bindings(cli))
        pipe.send_text(keys + "\r")
        return session.prompt(default=default)


def test_vi_navigation_keys():
    # Go to the start of the line, move right twice, then delete one character.
    assert prompt("abcd\x1b02ix") == "abd"
    assert prompt("abcd\x1bhx") == "abd"
    assert prompt("\x1b0ex", default="ab\ncd") == "b\ncd"
    assert prompt("\x1b0eax", default="ab\ncd") == "ab\nd"


def test_vi_navigation_keys_do_not_affect_typing():
    assert prompt("haei") == "haei"
    assert prompt("haei", mode=EditingMode.EMACS) == "haei"


@pytest.mark.parametrize("mapping", ["", "xyz", "aaaa", "a,b,c,d"])
def test_invalid_or_empty_navigation_keys_keep_vi_defaults(mapping):
    assert prompt("abc\x1bi!", mapping) == "ab!c"
