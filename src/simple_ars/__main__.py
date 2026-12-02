"""CLI entry: `uv run simple-ars questions.yaml` (design-plan §3)."""

from __future__ import annotations

import argparse
import asyncio
import os
import secrets
import signal
import socket
import subprocess
import sys
import webbrowser
from datetime import datetime
from pathlib import Path

import uvicorn

from .app import create_app
from .antigravity import DEFAULT_MODEL as AGY_DEFAULT_MODEL
from .antigravity import AgyRunner, tools_locked
from .grouping import ClaudeRunner, Grouper, check_available, console
from .questions import QuestionFileError, load_questions
from .state import Engine
from .storage import RunStorage
from .tunnel import QuickTunnel, TunnelSetupError, preflight, wait_healthy


def lan_ip() -> str:
    """Best-effort LAN address. A UDP connect sends no packets."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="simple-ars", description="Small self-hosted audience response system.")
    p.add_argument("questions", help="path to the question YAML file")
    p.add_argument("--port", type=int, default=8000)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--public-url", help="use this public URL (you run the tunnel yourself)")
    g.add_argument("--no-tunnel", action="store_true", help="same Wi-Fi only: http://<LAN IP>:<port>")
    p.add_argument("--runs-dir", default="runs", help="where per-run results go (default: runs/)")
    p.add_argument("--no-browser", action="store_true", help="don't open the presenter page")
    p.add_argument("--ai", choices=("claude", "antigravity"), default="claude",
                   help="AI CLI that groups text answers: claude (Claude Code, default) or antigravity (Google's agy)")
    p.add_argument("--ai-model", help=f"model for --ai antigravity (default {AGY_DEFAULT_MODEL}; list: agy models)")
    a = p.parse_args(argv)
    if a.ai_model and a.ai != "antigravity":
        p.error("--ai-model only applies to --ai antigravity (Claude always uses Haiku)")
    return a


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)

    try:
        qfile, warnings = load_questions(args.questions)
    except QuestionFileError as e:
        print(f"Question file {args.questions} has errors:", file=sys.stderr)
        for err in e.errors:
            print(f"  - {err}", file=sys.stderr)
        sys.exit(2)
    for w in warnings:
        print(f"warning: {w}", file=sys.stderr)

    run_dir = Path(args.runs_dir) / datetime.now().strftime("%Y%m%d-%H%M%S")
    storage = RunStorage(run_dir)
    engine = Engine(
        qfile,
        run_secret=secrets.token_bytes(32),
        presenter_key=secrets.token_urlsafe(18),  # 24 chars
        sink=storage,
        question_file=str(Path(args.questions).resolve()),
    )

    cloudflared = None
    if args.public_url:
        engine.public_url = args.public_url.rstrip("/")
        engine.tunnel_status = "starting"
        host = "127.0.0.1"
    elif args.no_tunnel:
        engine.public_url = f"http://{lan_ip()}:{args.port}"
        engine.tunnel_status = "lan"
        host = "0.0.0.0"
    else:
        try:
            cloudflared = preflight()
        except TunnelSetupError as e:
            print(str(e), file=sys.stderr)
            sys.exit(2)
        engine.tunnel_status = "starting"
        host = "127.0.0.1"

    engine.start()
    app = create_app(engine)

    def on_term(signum, frame):  # `kill` / logout: shut down like Ctrl-C so the CSVs get written
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, on_term)  # uvicorn restores and re-raises this after its own shutdown
    code = 0
    try:
        code = asyncio.run(serve(app, engine, host, args, run_dir, cloudflared))
    except KeyboardInterrupt:
        pass
    finally:
        engine.shutdown()
        storage.close()
        print("\nsimple-ars stopped. Results:", run_dir)
    sys.exit(code)


def keep_awake() -> None:
    """Keep the laptop (and its display) awake while the server runs."""
    if sys.platform == "darwin":
        subprocess.Popen(["caffeinate", "-dimsu", "-w", str(os.getpid())])
    elif sys.platform == "win32":
        import ctypes

        # ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED; lasts until this process exits.
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001 | 0x00000002)


async def serve(app, engine: Engine, host: str, args: argparse.Namespace, run_dir: Path, cloudflared: str | None) -> int:
    config = uvicorn.Config(app, host=host, port=args.port, log_level="warning", access_log=False, workers=1)
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve())
    while not server.started:
        if task.done():
            task.result()  # re-raise startup error (e.g. port in use)
            return 1
        await asyncio.sleep(0.05)

    presenter = f"http://localhost:{args.port}/present?key={engine.presenter_key}"
    tunnel: QuickTunnel | None = None
    side_tasks: list[asyncio.Task] = []

    # AI grouping: check the AI CLI in the background, then run the grouping loop (design-plan §8).
    runner: ClaudeRunner | AgyRunner = (
        AgyRunner(model=args.ai_model) if args.ai == "antigravity" else ClaudeRunner()
    )
    grouper = Grouper(engine, app.state.lock, runner)

    def log_check(kind: str, ok: bool, why: str) -> None:
        last = runner.last or {}
        engine.sink.ai_call({"kind": kind, "ai": runner.name, "ok": ok, "error": why or None,
                             "isolated": getattr(runner, "isolated", None), "command": last.get("command"),
                             "returncode": last.get("returncode"), "cli_output": last.get("stdout"),
                             "stderr": last.get("stderr") or None})

    def unavailable(why: str, fix: str) -> None:
        print(f"warning: AI grouping unavailable. {runner.label} said: {why}", file=sys.stderr)
        print("  Text questions will show raw answers. Polls are not affected.", file=sys.stderr)
        print(f"  Fix: {fix}", file=sys.stderr)

    async def ai_check() -> None:
        ok, why = await check_available(runner)
        log_check("startup_check", ok, why)
        if ok and isinstance(runner, AgyRunner):
            # agy can't switch its tools off; make sure the deny rules really block them (antigravity.py).
            ok, why = await tools_locked(runner)
            log_check("tool_lock_test", ok, why)
            if not ok:
                engine.ai_available = False
                engine.sink.event("ai_check", ok=False, detail=f"tool lock test: {why}")
                engine.bump()
                unavailable(f"safety test failed: {why}",
                            "this agy version doesn't honour the deny rules; use --ai claude, or update agy.")
                return
        engine.ai_available = ok
        engine.sink.event("ai_check", ok=ok, detail=why)
        engine.bump()
        if not ok:
            unavailable(why, runner.login_hint)
        else:
            mode = "" if getattr(runner, "isolated", True) else " (using your Claude settings files for login)"
            model = f", model {runner.model}, tools locked" if isinstance(runner, AgyRunner) else ""
            console(f"grouping ready ({runner.label} answered{model}){mode}")
            await grouper.loop()

    side_tasks.append(asyncio.create_task(ai_check()))

    if cloudflared:
        print("Starting Cloudflare Quick Tunnel…", flush=True)
        tunnel = QuickTunnel(cloudflared, args.port, engine.set_tunnel)
        side_tasks.append(asyncio.create_task(tunnel.run()))
        try:
            await asyncio.wait_for(asyncio.shield(tunnel.first_url), 120)  # includes startup retries
        except (TunnelSetupError, asyncio.TimeoutError) as e:
            msg = str(e) or "cloudflared did not print a public URL within 120s."
            print(f"Tunnel failed: {msg}", file=sys.stderr)
            print("Try again, or use --public-url / --no-tunnel.", file=sys.stderr)
            await tunnel.stop()
            server.should_exit = True
            await task
            return 2
    elif args.public_url:
        async def check_public() -> None:
            ok = await wait_healthy(engine.public_url or "")
            engine.set_tunnel("ready" if ok else "unverified", engine.public_url)
            if not ok:
                print(f"warning: {engine.public_url}/healthz did not answer — is your tunnel running?", file=sys.stderr)
        side_tasks.append(asyncio.create_task(check_public()))

    print("simple-ars ready", flush=True)
    print(f"Presenter:  {presenter}")
    print(f"Audience:   {engine.public_url}")
    made_up = "" if engine.qfile.code else "  (made up at start: set a top-level `code` in the file to fix it)"
    print(f"Code:       {engine.join_code}{made_up}")
    print(f"Results:    {run_dir}/", flush=True)
    keep_awake()
    if not args.no_browser:
        if sys.platform == "darwin":
            subprocess.Popen(["open", presenter])
        else:
            webbrowser.open(presenter)  # Windows / Linux default browser

    try:
        await task
    finally:
        grouper.stop()  # kills a running `claude -p` / `agy -p`
        if tunnel:
            await tunnel.stop()
        for t in side_tasks:
            t.cancel()
    return 0


if __name__ == "__main__":
    main()
