#!/usr/bin/env python3
"""Launch original simple-ars behind a Pinggy tunnel (Muse VM edition).

Why this exists (learned 2026-12-11):
- simple-ars finds the AI CLI with shutil.which("agy"), but agy lives in
  ~/.local/bin, which is NOT on this VM's default PATH. Without the PATH
  fix below, AI word-cloud grouping silently falls back to raw answers
  even after a successful Google login.
- AI grouping uses Muse itself: simple-ars 1.2.0 --ai openai pointed at the
  local Muse AI bridge (127.0.0.1:BRIDGE_PORT, default 8200; muse_ai_bridge.py + ars-ai-bridge
  hook), which routes each grouping prompt to a Muse worker. No API key.
- httpx crashes on this VM's NO_PROXY (bracketed [::1] entries), so the
  engine env gets a clean NO_PROXY=127.0.0.1,localhost.
- Only the engine port (ENGINE_PORT, default 8000) is tunnelled. The relay control API (RELAY_PORT, default 8100)
  is unauthenticated and must never be exposed publicly.
- Pinggy free tunnels expire after ~60 minutes and the URL changes each run.
- Run this from a shell that has the VM egress-proxy env vars (https_proxy);
  the systemd relay daemon does not have them and cannot do this.

Usage:
  launch_tunnel.py --check [questions.yaml]   # verify only, opens nothing
  launch_tunnel.py [questions.yaml]           # tunnel + engine, Ctrl-C stops
On stop, the newest runs/<timestamp>/ folder is zipped into exports/.
"""
import os, re, shutil, socket, subprocess, sys, time, zipfile
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
ENGINE_PORT = int(os.environ.get("ENGINE_PORT", "8000"))
BRIDGE_PORT = int(os.environ.get("BRIDGE_PORT", os.environ.get("MUSE_AI_BRIDGE_PORT", "8200")))
DEFAULT_YAML = ROOT / "questions" / "sample.yaml"

def fixed_env() -> dict:
    env = dict(os.environ)
    local_bin = str(Path.home() / ".local" / "bin")
    if local_bin not in env.get("PATH", "").split(":"):
        env["PATH"] = local_bin + ":" + env.get("PATH", "")
    env["NO_PROXY"] = env["no_proxy"] = "127.0.0.1,localhost"
    env["SIMPLE_ARS_AI_BASE_URL"] = f"http://127.0.0.1:{BRIDGE_PORT}/v1"
    env["SIMPLE_ARS_AI_MODEL"] = "muse"
    env["SIMPLE_ARS_AI_TIMEOUT"] = "300"
    return env

def port_free(port: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) != 0

def engine_cmd(yaml_path: Path, public_url: str | None) -> list[str]:
    cmd = [str(ROOT / "venv" / "bin" / "python"), "-m", "simple_ars",
           str(yaml_path), "--port", str(ENGINE_PORT), "--ai", "openai"]
    if public_url:
        cmd += ["--public-url", public_url]
    else:
        cmd += ["--no-tunnel"]
    return cmd

def check(yaml_path: Path) -> int:
    env = fixed_env()
    ok = True
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{BRIDGE_PORT}/healthz", timeout=3) as r:
            bridge = r.status == 200
    except Exception:
        bridge = False
    print(f"muse ai bridge: {f'up on 127.0.0.1:{BRIDGE_PORT}' if bridge else 'DOWN — grouping will be raw (start this instance\'s muse-ai-bridge unit)'}")
    print(f"questions: {yaml_path} ({'exists' if yaml_path.exists() else 'MISSING'})")
    ok &= yaml_path.exists()
    print(f"port {ENGINE_PORT}: {'free' if port_free(ENGINE_PORT) else 'IN USE — stop the old engine first'}")
    ok &= port_free(ENGINE_PORT)
    print(f"proxy env present: {'yes' if env.get('https_proxy') or env.get('HTTPS_PROXY') else 'NO — tunnel will likely fail from this shell'}")
    print("engine command would be:")
    print("  " + " ".join(engine_cmd(yaml_path, "https://<pinggy-url>")))
    print("check:", "OK" if ok else "problems above")
    return 0 if ok else 1

def start_pinggy(env: dict) -> tuple[subprocess.Popen, str]:
    proxy = env.get("https_proxy") or env.get("HTTPS_PROXY") or ""
    cmd = ["ssh", "-p", "443", "-o", "StrictHostKeyChecking=accept-new",
           "-o", "ServerAliveInterval=30", "-R", f"0:localhost:{ENGINE_PORT}"]
    if proxy:
        # nc -x cannot do proxy auth; proxy_connect.py reads https_proxy itself,
        # so credentials never appear in argv.
        cmd += ["-o", f"ProxyCommand={sys.executable} {ROOT / 'proxy_connect.py'} %h %p"]
    token_file = Path.home() / ".config" / "pinggy" / "token"
    token = token_file.read_text().strip() if token_file.exists() else ""
    if token:
        # Pro: HTTPS, persistent subdomain, no screening page, no 60-min cap.
        cmd.append(f"{token}@pro.pinggy.io")
    else:
        # Free: raw TCP, no browser screening page (HTTP tunnels show one;
        # X-Pinggy-No-Screen is client-side only). Plain http + port.
        cmd.append("tcp@a.pinggy.io")
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, env=env)
    deadline = time.time() + 45
    url = None
    while time.time() < deadline:
        line = proc.stdout.readline()
        if not line:
            break
        m = re.search(r"tcp://([A-Za-z0-9.-]+:\d+)", line) or re.search(r"(https://[A-Za-z0-9.-]+\.pinggy\.(?:link|net))", line)
        if m:
            url = m.group(1) if m.group(1).startswith("https://") else "http://" + m.group(1)
            break
    if not url:
        proc.kill()
        raise SystemExit("Pinggy tunnel did not produce a URL within 45s.")
    return proc, url

def package_latest_run() -> None:
    runs = sorted((ROOT / "runs").glob("20*"), key=lambda p: p.stat().st_mtime)
    if not runs:
        return
    latest = runs[-1]
    out = ROOT / "exports" / f"simple-ars-{latest.name}.zip"
    out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in latest.iterdir():
            if f.is_file():
                z.write(f, f"{latest.name}/{f.name}")
    print(f"Results packaged: {out}")

def main() -> int:
    args = [a for a in sys.argv[1:] if a != "--check"]
    yaml_path = Path(args[0]).expanduser() if args else DEFAULT_YAML
    if "--check" in sys.argv:
        return check(yaml_path)
    if check(yaml_path) != 0:
        return 1
    env = fixed_env()
    tunnel, url = start_pinggy(env)
    print(f"Tunnel: {url}  (free tier, ~60 min, URL changes next run)")
    try:
        subprocess.run(engine_cmd(yaml_path, url), cwd=ROOT, env=env)
    finally:
        tunnel.terminate()
        package_latest_run()
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
