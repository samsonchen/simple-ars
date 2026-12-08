"""The /make-ars-questions skill stays in step with the question-file loader."""

import re
from pathlib import Path

import pytest

from simple_ars.questions import QUESTION_KEYS, TOP_KEYS, QuestionFileError, parse_questions

SKILL = Path(__file__).resolve().parent.parent / ".claude" / "skills" / "make-ars-questions"
FILES = ("SKILL.md", "rules.md")


def _read(name: str) -> str:
    return (SKILL / name).read_text(encoding="utf-8")


def _yaml_blocks() -> list[tuple[str, int, str]]:
    blocks = []
    for name in FILES:
        for n, m in enumerate(re.finditer(r"^```yaml\n(.*?)^```", _read(name), re.M | re.S)):
            blocks.append((name, n + 1, m.group(1)))
    return blocks


def test_front_matter():
    text = _read("SKILL.md")
    assert text.startswith("---\n")
    head = text.split("\n---\n", 1)[0]
    fields = dict(line.split(":", 1) for line in head.splitlines()[1:] if ":" in line)
    assert fields["name"].strip() == "make-ars-questions"
    description = fields["description"].strip().strip('"')
    assert 0 < len(description) < 200


def test_yaml_blocks_load():
    blocks = _yaml_blocks()
    assert any(b.startswith("# wrong:") for _, _, b in blocks), "need at least one # wrong: example"
    assert sum(not b.startswith("# wrong:") for _, _, b in blocks) >= 3, "need one valid example per kind"
    for name, n, block in blocks:
        if block.startswith("# wrong:"):
            with pytest.raises(QuestionFileError):
                parse_questions(block)
        else:
            _, warnings = parse_questions(block)
            assert warnings == [], f"{name} yaml block {n}: {warnings}"


def test_rules_mention_every_key():
    rules = _read("rules.md")
    missing = [k for k in sorted(TOP_KEYS | QUESTION_KEYS) if f"`{k}`" not in rules]
    assert missing == []


def test_rules_state_the_limits():
    rules = _read("rules.md")
    for text in ("200", "2–8", "80", "[a-z0-9-]{1,40}", "4 digits", "audience: named"):
        assert text in rules, text


def test_english_only():
    for name in FILES:
        cjk = [c for c in _read(name) if "㐀" <= c <= "鿿"]
        assert cjk == [], name


def test_skill_points_to_examples():
    text = _read("SKILL.md")
    assert "examples/" in text
    assert "questions/sample" in text
