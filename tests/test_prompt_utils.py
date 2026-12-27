# -*- coding: utf-8 -*-


import sys
from io import StringIO

from litecli.packages.prompt_utils import confirm_destructive_query


def test_confirm_destructive_query_notty(monkeypatch):
    monkeypatch.setattr(sys, "stdin", StringIO())

    sql = "drop database foo;"
    assert confirm_destructive_query(sql) is None
