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


# ---- Cloudflare named tunnel (--cloudflare-tunnel-config) ----

from simple_ars.tunnel import NamedTunnel, read_named_config  # noqa: E402


def write_config(tmp_path, service="http://127.0.0.1:8000", hostname="vote.example.site", creds=True, tunnel_line=True):
    cred = tmp_path / "abc.json"
    if creds:
        cred.write_text("{}")
    lines = []
    if tunnel_line:
        lines.append("tunnel: abc")
    lines.append(f"credentials-file: {cred}")
    lines.append("ingress:")
    if hostname:
        lines += [f"  - hostname: {hostname}", f"    service: {service}"]
    lines.append("  - service: http_status:404")
    f = tmp_path / "simple-ars.yml"
    f.write_text("\n".join(lines) + "\n")
    return f


def test_named_config_gives_https_url(tmp_path):
    assert read_named_config(write_config(tmp_path), 8000) == "https://vote.example.site"
    assert read_named_config(write_config(tmp_path, service="http://localhost:8000/"), 8000) == "https://vote.example.site"


@pytest.mark.parametrize("kwargs, port, words", [
    ({"service": "http://127.0.0.1:9000"}, 8000, "--port"),
    ({"hostname": None}, 8000, "hostname"),
    ({"creds": False}, 8000, "credentials-file"),
    ({"tunnel_line": False}, 8000, "tunnel:"),
])
def test_named_config_errors_say_what_to_fix(tmp_path, kwargs, port, words):
    with pytest.raises(TunnelSetupError) as ei:
        read_named_config(write_config(tmp_path, **kwargs), port)
    assert words in str(ei.value)


def test_named_config_missing_file(tmp_path):
    with pytest.raises(TunnelSetupError, match="can't read"):
        read_named_config(tmp_path / "nope.yml", 8000)


def test_preflight_ignores_config_yaml_for_named_tunnel(tmp_path, monkeypatch):
    cfg = tmp_path / "config.yaml"
    cfg.write_text("x")
    monkeypatch.setattr(tunnel, "CONFIG_FILES", [cfg])
    monkeypatch.setattr(tunnel.shutil, "which", lambda _: "/bin/cloudflared")
    with pytest.raises(TunnelSetupError):
        tunnel.preflight()
    assert tunnel.preflight(quick=False) == "/bin/cloudflared"


NAMED_FAKE = """#!/bin/sh
echo "$@" > "{args}"
n=$(cat "{count}" 2>/dev/null || echo 0); n=$((n+1)); echo $n > "{count}"
if [ $n -le {fails} ]; then
  echo "2026-12-03T07:12:58Z ERR Couldn't start tunnel error=\\"failed to dial\\"" >&2; exit 1
fi
echo "2026-12-03T07:12:58Z INF Registered tunnel connection connIndex=0 location=tpe03 protocol=quic" >&2
sleep 30
"""


def test_named_tunnel_runs_config_and_keeps_url(tmp_path, monkeypatch):
    exe = tmp_path / "cloudflared"
    exe.write_text(NAMED_FAKE.format(args=tmp_path / "args", count=tmp_path / "count", fails=1))
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setattr(tunnel.asyncio, "sleep", _fast_sleep)

    async def go():
        statuses = []
        t = NamedTunnel(str(exe), tmp_path / "simple-ars.yml", "https://vote.example.site",
                        lambda st, url: statuses.append((st, url)))
        task = asyncio.create_task(t.run())
        try:
            return await asyncio.wait_for(asyncio.shield(t.first_url), 10), statuses
        finally:
            await t.stop()
            task.cancel()

    url, statuses = asyncio.run(go())
    assert url == "https://vote.example.site"
    assert {u for _, u in statuses} == {"https://vote.example.site"}  # a restart never changes the address
    assert (tmp_path / "count").read_text().strip() == "2"            # retried after the first failure
    assert (tmp_path / "args").read_text().split() == [
        "tunnel", "--no-autoupdate", "--config", str(tmp_path / "simple-ars.yml"), "run"]
