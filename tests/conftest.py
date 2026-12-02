import pytest

from simple_ars.questions import parse_questions
from simple_ars.state import Engine
from simple_ars.storage import NullStorage

SAMPLE = """
title: Test talk
language: en
questions:
  - id: q1
    code: "1111"
    type: choice
    title: First?
    options: [A, B, C]
  - id: q2
    type: text
    title: Second?
  - id: q3
    code: "3333"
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
