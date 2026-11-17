import os
import sqlite3

import pytest

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "usaspending_sample.zip")


@pytest.fixture(scope="session")
def cache(tmp_path_factory):
    from recompete.cli import main

    d = tmp_path_factory.mktemp("cache")
    assert main(["--cache", str(d), "build", FIXTURE]) == 0
    return str(d)


@pytest.fixture()
def con(cache):
    c = sqlite3.connect(os.path.join(cache, "awards.sqlite"))
    c.row_factory = sqlite3.Row
    yield c
    c.close()
