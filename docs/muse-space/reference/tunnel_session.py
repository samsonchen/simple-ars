#!/usr/bin/env python3
"""Start/stop a tunnel simple-ars session on behalf of the space.

Run by a Muse worker (has egress-proxy env) when the space writes a
tunnel request via the relay. Reports state back through the relay's
/tunnel/status so the space can show Presenter/Audience links + QR.
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TUNNEL = ROOT / "tunnel"
LOG = TUNNEL / "session.log"
RELAY = "http://127.0.0.1:8100"


def post_status(obj):
    req = urllib.request.Request(
        RELAY + "/tunnel/status", data=json.dumps(obj).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    urllib.request.urlopen(req, timeout=10).read()


def kill_existing():
    for pat in ("launch_tunnel.py", "simple_ars", "a.pinggy.io"):
        subprocess.run(["pkill", "-f", pat], capture_output=True)
    time.sleep(2)


def start(yaml_path, title):
    kill_existing()
    TUNNEL.mkdir(parents=True, exist_ok=True)
    with open(LOG, "w") as log:
        subprocess.Popen(
            [sys.executable, "-u", str(ROOT / "launch_tunnel.py"), yaml_path],
            cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, start_new_session=True)
    deadline = time.time() + 150
    info = {}
    while time.time() < deadline:
        text = LOG.read_text(errors="replace") if LOG.exists() else ""
        m = re.search(r"Presenter Remote:\s+(\S+)", text)
        if m:
            info["presenter_url"] = m.group(1)
        m = re.search(r"Audience:\s+(\S+)", text)
        if m:
            info["audience_url"] = m.group(1)
        m = re.search(r"Code:\s+(\d+)", text)
        if m:
            info["code"] = m.group(1)
        if "AI grouping ready" in text:
            info["ai_ready"] = True
        if info.get("presenter_url") and info.get("audience_url") and info.get("ai_ready"):
            break
        if "did not produce a URL" in text or "problems above" in text:
            post_status({"state": "error", "title": title,
                         "error": "tunnel launch failed", "log_tail": text[-800:]})
            return 1
        time.sleep(2)
    if not info.get("presenter_url"):
        post_status({"state": "error", "title": title,
                     "error": "tunnel launch timed out",
                     "log_tail": LOG.read_text(errors="replace")[-800:]})
        return 1
    post_status({"state": "running", "title": title, "started_at": time.time(),
                 "expires_at": time.time() + 3600, **info})
    print(json.dumps(info))
    return 0


def make_report(run_dir):
    """simple-ars final report: AI summary via Muse bridge, HTML -> PDF."""
    env = dict(os.environ)
    env.update({"SIMPLE_ARS_AI_BASE_URL": "http://127.0.0.1:8200/v1",
                "SIMPLE_ARS_AI_MODEL": "muse", "SIMPLE_ARS_AI_TIMEOUT": "300",
                "NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost"})
    try:
        subprocess.run([str(ROOT / "venv" / "bin" / "simple-ars-report"),
                        "--ai", "openai", str(run_dir)],
                       cwd=ROOT, env=env, timeout=420, capture_output=True, text=True)
    except Exception as e:
        print("report failed", e)
    html = run_dir / f"ars_report_{run_dir.name}.html"
    pdf = run_dir / f"ars_report_{run_dir.name}.pdf"
    if html.exists() and not pdf.exists():
        try:
            subprocess.run([str(ROOT / "venv" / "bin" / "python"), "-c",
                            "from weasyprint import HTML; import sys; "
                            "HTML(filename=sys.argv[1]).write_pdf(sys.argv[2])",
                            str(html), str(pdf)], timeout=180, capture_output=True)
        except Exception as e:
            print("pdf failed", e)
    return str(pdf) if pdf.exists() else (str(html) if html.exists() else None)


def stop():
    kill_existing()
    export = report = None
    runs = sorted((ROOT / "runs").glob("20*"), key=lambda p: p.stat().st_mtime)
    if runs:
        latest = runs[-1]
        report = make_report(latest)
        out = ROOT / "exports" / f"simple-ars-{latest.name}.zip"
        out.parent.mkdir(exist_ok=True)
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for f in latest.iterdir():
                if f.is_file():
                    z.write(f, f"{latest.name}/{f.name}")
        export = str(out)
    post_status({"state": "idle", "stopped_at": time.time(),
                 "export": export, "report": report})
    if report or export:
        (ROOT / "tunnel" / "notify.json").write_text(json.dumps(
            {"action": "send-files", "report": report, "export": export,
             "requested_at": time.time()}))
    print("stopped", export, report)
    return 0


if __name__ == "__main__":
    req = json.loads((TUNNEL / "request.json").read_text(encoding="utf-8"))
    if req.get("action") == "stop":
        sys.exit(stop())
    sys.exit(start(req["yaml"], req.get("title", "ARS")))
