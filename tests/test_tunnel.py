import asyncio
import stat

import pytest

from simple_ars import tunnel
from simple_ars.tunnel import QuickTunnel, TunnelSetupError

FAKE = """#!/bin/sh
n=$(cat "{count}" 2>/dev/null || echo 0); n=$((n+1)); echo $n > "{count}"
if [ $n -le {fails} ]; then
  echo "2026-12-02T07:19:47Z ERR quick tunnel provisioning failed with status 429" >&2; exit 1
fi
echo "INF |  https://reviewed-advance-lewis-traveling.trycloudflare.com  |" >&2
sleep 30
"""


def fake_cloudflared(tmp_path, fails):
    exe = tmp_path / "cloudflared"
    exe.write_text(FAKE.format(count=tmp_path / "count", fails=fails))
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    return str(exe)


def run_tunnel(exe, monkeypatch):
    monkeypatch.setattr(tunnel.asyncio, "sleep", _fast_sleep)

    async def go():
        statuses = []
        t = QuickTunnel(exe, 8000, lambda st, url: statuses.append(st))
        task = asyncio.create_task(t.run())
        try:
            return await asyncio.wait_for(asyncio.shield(t.first_url), 10)
        finally:
            await t.stop()
            task.cancel()
    return asyncio.run(go())


_real_sleep = asyncio.sleep


async def _fast_sleep(s):  # back-off and health-check waits, shortened
    await _real_sleep(min(s, 0.01))


def test_startup_retries_after_429(tmp_path, monkeypatch):
    url = run_tunnel(fake_cloudflared(tmp_path, fails=2), monkeypatch)
    assert url == "https://reviewed-advance-lewis-traveling.trycloudflare.com"
    assert (tmp_path / "count").read_text().strip() == "3"


def test_startup_gives_up_with_cloudflared_message(tmp_path, monkeypatch):
    with pytest.raises(TunnelSetupError) as ei:
        run_tunnel(fake_cloudflared(tmp_path, fails=99), monkeypatch)
    assert "429" in str(ei.value) and "5 tries" in str(ei.value)


def test_install_hint_per_platform():
    from simple_ars.tunnel import install_hint

    assert "brew install cloudflared" in install_hint("darwin")
    assert "winget install --id Cloudflare.cloudflared" in install_hint("win32")
    assert "developers.cloudflare.com" in install_hint("linux")
