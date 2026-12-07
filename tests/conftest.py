import pytest

from simple_ars.questions import parse_questions
from simple_ars.state import Engine
from simple_ars.storage import NullStorage

SAMPLE = """
title: Test talk
language: en
questions:
  - id: q1
    type: choice
    title: First?
    options: [A, B, C]
  - id: q2
    type: text
    title: Second?
  - id: q3
    type: choice
    title: Third?
    hide_results: true
    options: [Yes, No]
"""


@pytest.fixture
def qfile():
    return parse_questions(SAMPLE)[0]


@pytest.fixture
def sink():
    return NullStorage()


@pytest.fixture
def engine(qfile, sink):
    e = Engine(qfile, run_secret=b"s" * 32, presenter_key="k" * 24, sink=sink)
    e.public_url = "http://test.local"
    e.start()
    e.action("next", None)  # leave the title page; most tests start on q1
    return e


@pytest.fixture
def engine_sorting(qfile, sink):
    """Like `engine`, but the text question q2 has sort_answers."""
    from dataclasses import replace

    qs = list(qfile.questions)
    qs[1] = replace(qs[1], sort_answers="pick the 2 best answers")
    e = Engine(replace(qfile, questions=tuple(qs)), run_secret=b"s" * 32, presenter_key="k" * 24, sink=sink)
    e.public_url = "http://test.local"
    e.start()
    e.action("next", None)
    return e


NAMED = SAMPLE.replace("language: en\n", "language: en\naudience: named\n") + """  - id: board
    type: scoreboard
    title: Top guests
"""


@pytest.fixture
def engine_named(sink):
    """A named run (guest names, scoreboard as the 4th item), standing on q1."""
    e = Engine(parse_questions(NAMED)[0], run_secret=b"s" * 32, presenter_key="k" * 24, sink=sink)
    e.public_url = "http://test.local"
    e.start()
    e.action("next", None)
    return e
