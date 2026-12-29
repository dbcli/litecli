import time
from contextlib import closing
from queue import Queue
from unittest.mock import Mock, patch

import pytest

from litecli.sqlexecute import SQLExecute


@pytest.fixture
def refresher():
    from litecli.completion_refresher import CompletionRefresher

    return CompletionRefresher()


def test_ctor(refresher):
    """Refresher object should contain a few handlers.

    :param refresher:
    :return:

    """
    assert len(refresher.refreshers) > 0
    actual_handlers = list(refresher.refreshers.keys())
    expected_handlers = [
        "databases",
        "schemata",
        "tables",
        "functions",
        "special_commands",
    ]
    assert expected_handlers == actual_handlers


@pytest.mark.parametrize("uri", ["file:notes?mode=memory", "file:my%20notes.db?mode=rwc"])
def test_refresh_uses_the_connected_database_for_file_uris(refresher, tmp_path, monkeypatch, uri):
    monkeypatch.chdir(tmp_path)
    executor = SQLExecute(uri)
    assert executor.conn is not None
    with closing(executor.conn) as conn:
        conn.execute("CREATE TABLE books(title TEXT)")
        results = Queue()
        refresher.refresh(executor, results.put)
        completer = results.get(timeout=5)
        assert "books" in completer.all_completions
        assert not (tmp_path / executor.dbname).exists()


def test_refresh_called_once(refresher):
    """

    :param refresher:
    :return:
    """
    callbacks = Mock()
    sqlexecute = Mock(is_memory=False)

    with patch.object(refresher, "_bg_refresh") as bg_refresh:
        actual = refresher.refresh(sqlexecute, callbacks)
        time.sleep(1)  # Wait for the thread to work.
        assert len(actual) == 1
        assert len(actual[0]) == 4
        assert actual[0][3] == "Auto-completion refresh started in the background."
        bg_refresh.assert_called_with(sqlexecute, callbacks, {})


def test_refresh_called_twice(refresher):
    """If refresh is called a second time, it should be restarted.

    :param refresher:
    :return:

    """
    callbacks = Mock()

    sqlexecute = Mock(is_memory=False)

    def dummy_bg_refresh(*args):
        time.sleep(3)  # seconds

    refresher._bg_refresh = dummy_bg_refresh

    actual1 = refresher.refresh(sqlexecute, callbacks)
    time.sleep(1)  # Wait for the thread to work.
    assert len(actual1) == 1
    assert len(actual1[0]) == 4
    assert actual1[0][3] == "Auto-completion refresh started in the background."

    actual2 = refresher.refresh(sqlexecute, callbacks)
    time.sleep(1)  # Wait for the thread to work.
    assert len(actual2) == 1
    assert len(actual2[0]) == 4
    assert actual2[0][3] == "Auto-completion refresh restarted."


def test_refresh_with_callbacks(refresher):
    """Callbacks must be called.

    :param refresher:

    """
    callbacks = [Mock()]
    sqlexecute_class = Mock()
    sqlexecute = Mock(is_memory=False)

    with patch("litecli.completion_refresher.SQLExecute", sqlexecute_class):
        # Set refreshers to 0: we're not testing refresh logic here
        refresher.refreshers = {}
        refresher.refresh(sqlexecute, callbacks)
        time.sleep(1)  # Wait for the thread to work.
        assert callbacks[0].call_count == 1
