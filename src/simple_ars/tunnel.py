"""cloudflared Quick Tunnel supervisor (design-plan §12)."""

from __future__ import annotations

import asyncio
import re
import shutil
import sys
import time
from pathlib import Path
from typing import Callable

import httpx

STARTUP_ATTEMPTS = 5  # e.g. Cloudflare answers 429 when too many Quick Tunnels were made recently
URL_RE = re.compile(r"https://[a-z0-9]+(?:-[a-z0-9]+)+\.trycloudflare\.com")  # not api.trycloudflare.com
CONFIG_FILES = [Path.home() / ".cloudflared" / "config.yaml", Path.home() / ".cloudflared" / "config.yml"]
INSTALL_COMMANDS = {
    "darwin": "brew install cloudflared",
    "win32": "winget install --id Cloudflare.cloudflared   (then open a new terminal)",
}


def install_hint(platform: str = sys.platform) -> str:
    how = INSTALL_COMMANDS.get(platform, "see https://developers.cloudflare.com/tunnel/downloads/")
    return f"Install cloudflared: {how} — or use --public-url / --no-tunnel"
CONFIG_HINT = (
    "Quick Tunnels refuse to start while ~/.cloudflared/config.yaml exists.\n"
    "Rename that file while presenting, or run your own tunnel and use --public-url."
)


class TunnelSetupError(Exception):
    pass


def preflight() -> str:
    """Return the cloudflared path, or raise TunnelSetupError with a fix the user can apply."""
    exe = shutil.which("cloudflared")
    if exe is None:
        raise TunnelSetupError(install_hint())
    for f in CONFIG_FILES:
        if f.exists():
            raise TunnelSetupError(f"Found {f}.\n{CONFIG_HINT}")
    return exe


async def wait_healthy(url: str, timeout: float = 30.0) -> bool:
    """Poll <url>/healthz until it says ok. New trycloudflare hostnames can take a few seconds to resolve."""
    deadline = time.monotonic() + timeout
    async with httpx.AsyncClient(timeout=5.0) as client:
        while time.monotonic() < deadline:
            try:
                r = await client.get(f"{url}/healthz")
                if r.status_code == 200 and r.text.strip() == "ok":
                    return True
            except httpx.HTTPError:
                pass
            await asyncio.sleep(1.0)
    return False


class QuickTunnel:
    """Runs `cloudflared tunnel --url`, reads the public URL, restarts with back-off if it exits.

    on_status(status, url) is called with status in starting | ready | unverified | down.
    """

    def __init__(self, exe: str, port: int, on_status: Callable[[str, str | None], None]):
        self.exe = exe
        self.port = port
        self.on_status = on_status
        self.proc: asyncio.subprocess.Process | None = None
        self.url: str | None = None
        self._stopping = False
        self.fatal: str | None = None
        self.last_error: str | None = None
        self.first_url = asyncio.get_event_loop().create_future()

    async def run(self) -> None:
        backoff = 2.0
        attempts = 0
        while not self._stopping:
            started = time.monotonic()
            found = await self._run_once()
            if self._stopping or self.fatal:
                return
            if not found and not self.first_url.done():
                attempts += 1
                said = f" (cloudflared said: {self.last_error})" if self.last_error else ""
                if attempts >= STARTUP_ATTEMPTS:
                    self._fail_first(f"cloudflared could not create a tunnel after {attempts} tries.{said}")
                    return
                print(f"Tunnel attempt {attempts} failed{said}; retrying in {backoff:.0f}s…", file=sys.stderr, flush=True)
            self.on_status("down", self.url)
            if time.monotonic() - started > 60:
                backoff = 2.0  # it ran for a while; restart quickly
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 30.0)

    async def _run_once(self) -> bool:
        """Run cloudflared until it exits. Returns whether it printed a public URL."""
        self.on_status("starting", self.url)
        self.proc = await asyncio.create_subprocess_exec(
            self.exe, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{self.port}",
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        assert self.proc.stderr is not None
        found = False
        while True:
            line_b = await self.proc.stderr.readline()
            if not line_b:
                break
            line = line_b.decode(errors="replace")
            if " ERR " in line or line.startswith("failed") or " failed " in line.lower():
                self.last_error = line.strip()[-300:]
            if "config.yaml" in line and "quick tunnel" in line.lower():
                self.fatal = CONFIG_HINT
                self._fail_first(CONFIG_HINT)
            if not found:
                m = URL_RE.search(line)
                if m:
                    found = True
                    self.url = m.group(0)
                    self.on_status("starting", self.url)  # QR codes can use it while we verify
                    if not self.first_url.done():
                        self.first_url.set_result(self.url)
                    asyncio.create_task(self._verify(self.url))
        await self.proc.wait()
        return found

    def _fail_first(self, msg: str) -> None:
        if not self.first_url.done():
            self.first_url.set_exception(TunnelSetupError(msg))

    async def _verify(self, url: str) -> None:
        # Querying a brand-new hostname too early makes macOS cache "not found" for a while, so wait a bit.
        await asyncio.sleep(5)
        first = True
        while url == self.url and self.proc and self.proc.returncode is None:
            ok = await wait_healthy(url, timeout=30)
            if url != self.url:
                return
            if ok:
                self.on_status("ready", url)
                return
            if first:
                self.on_status("unverified", url)
                first = False
            await asyncio.sleep(5)

    async def stop(self) -> None:
        self._stopping = True
        p = self.proc
        if p and p.returncode is None:
            p.terminate()
            try:
                await asyncio.wait_for(p.wait(), 5)
            except asyncio.TimeoutError:
                p.kill()
