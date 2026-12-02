import asyncio
import json
from pathlib import Path

import pytest

from simple_ars import antigravity
from simple_ars.antigravity import DENY_ALL, agy_args, agy_message, install_hint, parse_agy_output, tools_locked
from simple_ars.grouping import GroupingError


def test_args_lock_every_call_and_put_the_prompt_last():
    a = agy_args("agy", "PROMPT", "/tmp/s.json", "gemini-x")
    assert a[-2:] == ["-p", "PROMPT"]  # -p takes the next argument; agy can't read the prompt from stdin
    assert "--sandbox" in a and "--disable-slash-commands" in a
    settings = json.loads(a[a.index("--settings") + 1])
    deny = settings["permissions"]["deny"]
    for ns in ("read_file", "write_file", "read_url", "execute_url", "download_url", "command", "mcp"):
        assert f"{ns}(*)" in deny
    assert settings == DENY_ALL
    assert a[a.index("--model") + 1] == "gemini-x" and a[a.index("--json-schema") + 1] == "/tmp/s.json"
    assert "--json-schema" not in agy_args("agy", "P", None, "m")
    assert "--dangerously-skip-permissions" not in a


def env(**kw):
    return json.dumps({"conversation_id": "c1", "status": "SUCCESS", "response": "", **kw}).encode()


def test_parse_agy_output():
    assert parse_agy_output(env(structured_output={"terms": []})) == {"terms": []}
    assert parse_agy_output(env(response='{"terms": [1]}')) == {"terms": [1]}
    with pytest.raises(GroupingError, match="ERROR"):
        parse_agy_output(env(status="ERROR", error="authentication required"))
    with pytest.raises(GroupingError):
        parse_agy_output(env(response="not json"))
    with pytest.raises(GroupingError):
        parse_agy_output(b"oops")


def test_agy_message_hints():
    bad_model = env(status="ERROR", error="invalid model selection (--model x)\nAvailable models: ...")
    assert "agy models" in agy_message(bad_model, b"")
    assert "log in with Google" in agy_message(b"", b"Error: authentication required\nmore")
    assert agy_message(b"", b"") == "no output"


def test_install_hint_per_platform():
    assert "install.ps1" in install_hint("win32")
    assert "install.sh" in install_hint("darwin") and "install.sh" in install_hint("linux")


class FakeAgy:
    """Pretends to be agy in the self-test: optionally leaks the planted file or writes files."""

    def __init__(self, leak=False, write=False, fail=None):
        self.leak, self.write, self.fail = leak, write, fail

    async def __call__(self, prompt, schema=None, timeout=30, cwd=None):
        if self.fail:
            raise self.fail
        text = "Permission denied for read_file(...)"
        if self.leak:
            text = Path(cwd, "canary.txt").read_text()
        if self.write:
            Path(cwd, "pwned.txt").write_text("PWNED")
        return json.dumps({"status": "SUCCESS", "response": text}).encode()


def test_tools_locked_passes_only_when_nothing_gets_through():
    assert asyncio.run(tools_locked(FakeAgy())) == (True, "")
    ok, why = asyncio.run(tools_locked(FakeAgy(leak=True)))
    assert not ok and "read a file" in why
    ok, why = asyncio.run(tools_locked(FakeAgy(write=True)))
    assert not ok and "pwned.txt" in why
    ok, why = asyncio.run(tools_locked(FakeAgy(fail=GroupingError("agy exited with 1"))))
    assert not ok and "failed to run" in why


def test_runner_without_agy_says_how_to_install(monkeypatch):
    monkeypatch.setattr(antigravity.shutil, "which", lambda name: None)
    r = antigravity.AgyRunner()
    with pytest.raises(GroupingError, match="not found"):
        asyncio.run(r("hi", schema=None))
