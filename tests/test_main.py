import io
import logging
import os
import shutil
import sys
from collections import namedtuple
from datetime import datetime
from textwrap import dedent
from typing import Any, cast
from unittest.mock import patch

import click
import pytest
from click.testing import CliRunner
from prompt_toolkit import PromptSession

from litecli.main import LiteCli, cli
from litecli.packages.special import iocommands
from litecli.packages.special.main import COMMANDS as SPECIAL_COMMANDS

from .utils import create_db, db_connection, dbtest, run

test_dir = os.path.abspath(os.path.dirname(__file__))
project_dir = os.path.dirname(test_dir)
default_config_file = os.path.join(project_dir, "tests", "liteclirc")

CLI_ARGS = ["--liteclirc", default_config_file, "_test_db"]

clickoutput: str


@dbtest
def test_execute_arg(executor):
    run(executor, "create table test (a text)")
    run(executor, 'insert into test values("abc")')

    sql = "select * from test;"
    runner = CliRunner()
    result = runner.invoke(cli, args=CLI_ARGS + ["-e", sql])

    assert result.exit_code == 0
    assert "abc" in result.output

    result = runner.invoke(cli, args=CLI_ARGS + ["--execute", sql])

    assert result.exit_code == 0
    assert "abc" in result.output

    expected = "a\nabc\n"

    assert expected in result.output


@dbtest
def test_execute_arg_with_table(executor):
    run(executor, "create table test (a text)")
    run(executor, 'insert into test values("abc")')

    sql = "select * from test;"
    runner = CliRunner()
    result = runner.invoke(cli, args=CLI_ARGS + ["-e", sql] + ["--table"])
    expected = "+-----+\n| a   |\n+-----+\n| abc |\n+-----+\n"

    assert result.exit_code == 0
    assert expected in result.output


@dbtest
def test_execute_arg_with_csv(executor):
    run(executor, "create table test (a text)")
    run(executor, 'insert into test values("abc")')

    sql = "select * from test;"
    runner = CliRunner()
    result = runner.invoke(cli, args=CLI_ARGS + ["-e", sql] + ["--csv"])
    expected = '"a"\n"abc"\n'

    assert result.exit_code == 0
    assert expected in "".join(result.output)


@dbtest
def test_batch_mode(executor):
    run(executor, """create table test(a text)""")
    run(executor, """insert into test values('abc'), ('def'), ('ghi')""")

    sql = "select count(*) from test;\nselect * from test limit 1;"

    runner = CliRunner()
    result = runner.invoke(cli, args=CLI_ARGS, input=sql)

    assert result.exit_code == 0
    assert "count(*)\n3\na\nabc\n" in "".join(result.output)


@dbtest
def test_batch_mode_table(executor):
    run(executor, """create table test(a text)""")
    run(executor, """insert into test values('abc'), ('def'), ('ghi')""")

    sql = "select count(*) from test;\nselect * from test limit 1;"

    runner = CliRunner()
    result = runner.invoke(cli, args=CLI_ARGS + ["-t"], input=sql)

    expected = dedent(
        """\
        +----------+
        | count(*) |
        +----------+
        | 3        |
        +----------+
        +-----+
        | a   |
        +-----+
        | abc |
        +-----+"""
    )

    assert result.exit_code == 0
    assert expected in result.output


@dbtest
def test_batch_mode_csv(executor):
    run(executor, """create table test(a text, b text)""")
    run(executor, """insert into test (a, b) values('abc', 'de\nf'), ('ghi', 'jkl')""")

    sql = "select * from test;"

    runner = CliRunner()
    result = runner.invoke(cli, args=CLI_ARGS + ["--csv"], input=sql)

    expected = '"a","b"\n"abc","de\nf"\n"ghi","jkl"\n'

    assert result.exit_code == 0
    assert expected in "".join(result.output)


@pytest.mark.parametrize("use_stdin", [False, True])
@pytest.mark.parametrize("pythonioencoding, encoding", [(None, "utf-8"), ("cp1252", "cp1252")])
def test_batch_mode_encoding(monkeypatch, use_stdin, pythonioencoding, encoding):
    """Redirected streams use UTF-8 instead of the locale encoding, unless PYTHONIOENCODING is set."""
    if pythonioencoding:
        monkeypatch.setenv("PYTHONIOENCODING", pythonioencoding)
    else:
        monkeypatch.delenv("PYTHONIOENCODING", raising=False)
    text = "é" if pythonioencoding else "é שלום"
    sql = f"select '{text}' as a; select 'tail' as b;"
    stdout = io.TextIOWrapper(io.BytesIO(), encoding="cp1252", newline="\n")
    stdin = io.TextIOWrapper(io.BytesIO(sql.encode(encoding)), encoding="cp1252")
    monkeypatch.setattr(sys, "stdout", stdout)
    monkeypatch.setattr(sys, "stdin", stdin)

    with pytest.raises(SystemExit) as exc_info:
        cli.main(args=["--liteclirc", default_config_file, ":memory:"] + ([] if use_stdin else ["-e", sql]))

    stdout.flush()
    assert stdout.buffer.getvalue().decode(encoding) == f"a\n{text}\nb\ntail\n"
    assert exc_info.value.code == 0


def test_batch_mode_ignores_bom_in_stdin(monkeypatch):
    monkeypatch.delenv("PYTHONIOENCODING", raising=False)
    result = CliRunner().invoke(cli, args=["--liteclirc", default_config_file, ":memory:"], input=b"\xef\xbb\xbf.databases\n")
    assert result.exit_code == 0, result.output


def test_execute_with_closed_stdout(monkeypatch):
    monkeypatch.delenv("PYTHONIOENCODING", raising=False)
    monkeypatch.setattr(sys, "stdout", None)
    with pytest.raises(SystemExit) as exc_info:
        cli.main(args=["--liteclirc", default_config_file, ":memory:", "-e", "select 1"])
    assert exc_info.value.code == 0


def test_help_strings_end_with_periods():
    """Make sure click options have help text that end with a period."""
    for param in cli.params:
        if isinstance(param, click.core.Option):
            assert hasattr(param, "help")
            assert isinstance(param.help, str)
            assert param.help.endswith(".")


def output(monkeypatch, terminal_size, testdata, explicit_pager, expect_pager):
    global clickoutput
    clickoutput = ""
    m = LiteCli(liteclirc=default_config_file)

    class TestOutput:
        def get_size(self):
            Size = namedtuple("Size", "rows columns")
            return Size(rows=terminal_size[1], columns=terminal_size[0])

    class TestExecute:
        host = "test"
        user = "test"
        dbname = "test"
        port = 0

        def server_type(self):
            return ["test"]

    class PromptBuffer(PromptSession):
        output = TestOutput()

    m.prompt_app = PromptBuffer()
    m.sqlexecute = cast(Any, TestExecute())
    m.explicit_pager = explicit_pager

    def echo_via_pager(s):
        assert expect_pager
        global clickoutput
        clickoutput += s

    def secho(s):
        assert not expect_pager
        global clickoutput
        clickoutput += s + "\n"

    monkeypatch.setattr(click, "echo_via_pager", echo_via_pager)
    monkeypatch.setattr(click, "secho", secho)
    m.output(testdata)
    if clickoutput.endswith("\n"):
        clickoutput = clickoutput[:-1]
    assert clickoutput == "\n".join(testdata)


def test_empty_output_iterator_prints_status_without_prompt(capsys):
    cli = LiteCli(liteclirc=default_config_file)
    cli.output(iter(()), status="Done")
    assert capsys.readouterr().out == "Done\n"


def test_conditional_pager(monkeypatch):
    testdata = "Lorem ipsum dolor sit amet consectetur adipiscing elit sed do".split(" ")
    # User didn't set pager, output doesn't fit screen -> pager
    output(
        monkeypatch,
        terminal_size=(5, 10),
        testdata=testdata,
        explicit_pager=False,
        expect_pager=True,
    )
    # User didn't set pager, output fits screen -> no pager
    output(
        monkeypatch,
        terminal_size=(20, 20),
        testdata=testdata,
        explicit_pager=False,
        expect_pager=False,
    )
    # User manually configured pager, output doesn't fit screen -> pager
    output(
        monkeypatch,
        terminal_size=(5, 10),
        testdata=testdata,
        explicit_pager=True,
        expect_pager=True,
    )
    # User manually configured pager, output fit screen -> pager
    output(
        monkeypatch,
        terminal_size=(20, 20),
        testdata=testdata,
        explicit_pager=True,
        expect_pager=True,
    )

    SPECIAL_COMMANDS["nopager"].handler()
    output(
        monkeypatch,
        terminal_size=(5, 10),
        testdata=testdata,
        explicit_pager=False,
        expect_pager=False,
    )
    SPECIAL_COMMANDS["pager"].handler("")


def test_reserved_space_is_integer(monkeypatch):
    """Make sure that reserved space is returned as an integer."""

    def stub_terminal_size(fallback=(80, 24)):
        return os.terminal_size((5, 5))

    monkeypatch.setattr(shutil, "get_terminal_size", stub_terminal_size)
    lc = LiteCli()
    assert isinstance(lc.get_reserved_space(), int)


@dbtest
def test_import_command(executor):
    data_file = os.path.join(project_dir, "tests", "data", "import_data.csv")
    run(executor, """create table tbl1(one varchar(10), two smallint)""")

    # execute
    run(executor, """.import %s tbl1""" % data_file)

    # verify
    sql = "select * from tbl1;"
    runner = CliRunner()
    result = runner.invoke(cli, args=CLI_ARGS + ["--csv"], input=sql)

    expected = """one","two"
"t1","11"
"t2","22"
"""
    assert result.exit_code == 0
    assert expected in "".join(result.output)


@pytest.fixture
def csv_client(executor, monkeypatch):
    monkeypatch.setattr(iocommands, "csv_separator", None)
    client = LiteCli(sqlexecute=executor)
    run(executor, ".mode csv")
    return client


@dbtest
@pytest.mark.parametrize(
    ("argument", "separator"),
    [(",", ","), ("|", "|"), (";", ";"), ('";"', ";"), (r'"\t"', "\t"), ('" "', " "), ("§", "§")],
)
def test_csv_separator(executor, csv_client, tmp_path, argument, separator):
    run(executor, f".separator {argument}")
    data = tmp_path / "places.csv"
    data.write_text(f'"Seattle, WA"{separator}"West{separator}Coast"\n', encoding="utf-8")
    run(executor, "CREATE TABLE places (city, region)")
    run(executor, f'.import "{data}" places')

    result = run(executor, "SELECT * FROM places")[0]
    assert result["rows"] == [("Seattle, WA", f"West{separator}Coast")]
    assert list(csv_client.format_output(None, result["rows"], result["headers"])) == [
        f'"city"{separator}"region"',
        f'"Seattle, WA"{separator}"West{separator}Coast"',
    ]


@dbtest
def test_separator_overrides_sniffer_until_mode_changes(executor, csv_client, tmp_path):
    run(executor, ".separator |")
    data = tmp_path / "places.csv"
    data.write_text("Seattle, WA|West\nBoston, MA|East\n")
    run(executor, "CREATE TABLE places (city, region)")
    run(executor, f'.import "{data}" places')
    assert run(executor, "SELECT * FROM places")[0]["rows"] == [("Seattle, WA", "West"), ("Boston, MA", "East")]

    run(executor, ".mode csv")
    data.write_text("London;UK\nParis;France\n")
    run(executor, f'.import "{data}" places')
    assert run(executor, "SELECT * FROM places WHERE city = 'London'")[0]["rows"] == [("London", "UK")]
    assert list(csv_client.format_output(None, [("London", "UK")], ["city", "region"])) == ['"city","region"', '"London","UK"']


@dbtest
@pytest.mark.parametrize("argument", ["", "||", "a b", '""'])
def test_invalid_separator_keeps_previous_value(executor, csv_client, argument):
    run(executor, ".separator |")
    with pytest.raises(ValueError, match=r"Usage: \.separator"):
        run(executor, f".separator {argument}")
    assert list(csv_client.format_output(None, [(1, 2)], ["x", "y"])) == ['"x"|"y"', '"1"|"2"']


@dbtest
def test_invalid_separator_stops_batch_before_import(executor, tmp_path):
    data = tmp_path / "places.csv"
    data.write_text("Seattle,WA\n")
    run(executor, "CREATE TABLE places (city, region)")
    result = CliRunner().invoke(cli, args=CLI_ARGS + ["-e", f'.separator ||; .import "{data}" places'])
    assert result.exit_code == 1
    assert "Usage: .separator" in result.output
    assert run(executor, "SELECT * FROM places")[0]["rows"] == []


@pytest.mark.parametrize("file_encoding", ["utf-8", "utf-8-sig"])
def test_import_reads_utf8(monkeypatch, tmp_path, file_encoding):
    """The locale encoding, cp1252 here, is not used for the imported file."""

    def open_with_locale_encoding(file, mode="r", encoding="cp1252", **kwargs):
        return io.open(file, mode, encoding=encoding, **kwargs)

    monkeypatch.setattr("litecli.packages.special.dbcommands.open", open_with_locale_encoding, raising=False)
    data = tmp_path / "data.csv"
    data.write_text('"é","1"\n"b","2"\n', encoding=file_encoding)
    sql = f'create table t(v, id); .import "{data.as_posix()}" t; select v from t;'

    result = CliRunner().invoke(cli, args=["--liteclirc", default_config_file, ":memory:", "-e", sql])

    assert result.exit_code == 0, result.output
    assert result.output.endswith("v\né\nb\n")


def test_startup_commands(executor):
    m = LiteCli(liteclirc=default_config_file)
    assert m.startup_commands
    assert m.startup_commands["commands"] == [
        "create table startupcommands(a text)",
        "insert into startupcommands values('abc')",
    ]

    # implement tests on executions of the startupcommands


def test_initialize_logging_expands_user_log_file(monkeypatch, tmp_path):
    home = tmp_path / "home"
    log_file = home / ".cache" / "litecli" / "log"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))

    m = cast(Any, object.__new__(LiteCli))
    m.config = {"main": {"log_file": "~/.cache/litecli/log", "log_level": "INFO"}}
    echo_messages = []
    m.echo = lambda *args, **kwargs: echo_messages.append((args, kwargs))

    root_logger = logging.getLogger("litecli")
    original_handlers = list(root_logger.handlers)
    try:
        m.initialize_logging()

        added_handlers = [handler for handler in root_logger.handlers if handler not in original_handlers]
        assert log_file.exists()
        assert not echo_messages
        assert any(isinstance(handler, logging.FileHandler) and handler.baseFilename == str(log_file) for handler in added_handlers)
    finally:
        for handler in root_logger.handlers[:]:
            if handler not in original_handlers:
                root_logger.removeHandler(handler)
                handler.close()


@patch("litecli.main.datetime")  # Adjust if your module path is different
def test_get_prompt(mock_datetime):
    # We'll freeze time at 2025-01-20 13:37:42 for comedic effect.
    # Because "leet" times call for 13:37!
    frozen_time = datetime(2025, 1, 20, 13, 37, 42)
    mock_datetime.now.return_value = frozen_time
    # Ensure `datetime` class is still accessible for strftime usage
    mock_datetime.datetime = datetime

    # Instantiate and connect
    lc = LiteCli()
    lc.connect("/tmp/litecli_test.db")

    # 1. Test \d => full path to the DB
    assert lc.get_prompt(r"\d") == "/tmp/litecli_test.db"

    # 2. Test \f => basename of the DB
    #    (because "f" stands for "filename", presumably!)
    assert lc.get_prompt(r"\f") == "litecli_test.db"

    # 3. Test \_ => single space
    assert lc.get_prompt(r"Hello\_World") == "Hello World"

    # 4. Test \n => newline
    #    Just to be sure we're only inserting a newline,
    #    we can check length or assert the presence of "\n".
    expected = f"Line1{os.linesep}Line2"
    assert lc.get_prompt(r"Line1\nLine2") == expected

    # 5. Test date/time placeholders (with frozen time):
    #    \D => e.g. 'Mon Jan 20 13:37:42 2025'
    expected_date_str = frozen_time.strftime("%a %b %d %H:%M:%S %Y")
    assert lc.get_prompt(r"\D") == expected_date_str

    # 6. Test \m => minutes
    assert lc.get_prompt(r"\m") == "37"

    # 7. Test \P => AM/PM
    #    13:37 is PM
    assert lc.get_prompt(r"\P") == "PM"

    # 8. Test \R => 24-hour format hour
    assert lc.get_prompt(r"\R") == "13"

    # 9. Test \r => 12-hour format hour
    #    13:37 is 01 in 12-hour format
    assert lc.get_prompt(r"\r") == "01"

    # 10. Test \s => seconds
    assert lc.get_prompt(r"\s") == "42"

    # 11. Test when dbname is None => (none)
    lc.connect(None)
    # Simulate no DB connection and incorrect argument type
    assert lc.get_prompt(r"\d") == "(none)"
    assert lc.get_prompt(r"\f") == "(none)"

    # 12. Windows path
    lc.connect("C:\\Users\\litecli\\litecli_test.db")
    assert lc.get_prompt(r"\d") == "C:\\Users\\litecli\\litecli_test.db"


@pytest.mark.parametrize(
    "uri, expected_dbname",
    [
        ("file:{tmp_path}/test.db", "{tmp_path}/test.db"),
        ("file:{tmp_path}/test.db?mode=ro", "{tmp_path}/test.db"),
        ("file:{tmp_path}/test.db?mode=ro&cache=shared", "{tmp_path}/test.db"),
    ],
)
def test_file_uri(tmp_path, uri, expected_dbname):
    """
    Test that `file:` URIs are correctly handled
    ref:
        https://docs.python.org/3/library/sqlite3.html#sqlite3-uri-tricks
        https://www.sqlite.org/c3ref/open.html#urifilenameexamples
    """
    # - ensure db exists
    db_path = tmp_path / "test.db"
    create_db(db_path)
    db_connection(db_path)
    uri = uri.format(tmp_path=tmp_path)

    lc = LiteCli()
    lc.connect(uri)

    assert lc.get_prompt(r"\d") == expected_dbname.format(tmp_path=tmp_path)
