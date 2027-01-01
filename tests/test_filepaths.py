from litecli.config import ensure_dir_exists
from litecli.packages.filepaths import dir_path_exists


def test_current_directory_filenames(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert dir_path_exists("history")
    ensure_dir_exists("litecli.log")
    assert not list(tmp_path.iterdir())


def test_missing_parent_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert not dir_path_exists("logs/session.log")
    ensure_dir_exists("logs/session.log")
    assert dir_path_exists("logs/session.log")
