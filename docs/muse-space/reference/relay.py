#!/usr/bin/env python3
"""ARS relay daemon: localhost control API between the Muse space and the
original simple-ars engine (tunnel edition).

The space (question creator UI) cannot spawn processes, open tunnels, or
wake agents. This daemon is the narrow bridge:

  Muse space --HTTP--> relay (127.0.0.1:8100) --request files--> hooks
                                                              |
                                              Muse worker (has proxy env)
                                                              v
                                    Pinggy tunnel + simple-ars engine (8000)

The daemon itself never opens the tunnel: under systemd it has no
egress-proxy credentials. It records requests as JSON files under
tunnel/; Muse hooks poll those files and wake a worker agent, which
does the privileged work and reports state back through this API.

Stdlib only. Run:  python3 relay.py
Env: RELAY_PORT (default 8100), RELAY_WORKDIR (default: parent of the
directory containing this file; canonical layout ~/workspace/ars-muse-space
with this file in relay/).

SECURITY: this API is unauthenticated. Bind loopback only and NEVER
tunnel port 8100 (or the AI bridge on 8200) to the public internet.
Only the simple-ars engine port (8000), whose presenter side is
protected by its presenter key, is ever exposed.
"""

from __future__ import annotations

import base64
import json
import os
import re
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

WORKDIR = Path(os.environ.get("RELAY_WORKDIR", Path(__file__).resolve().parent.parent))
RELAY_PORT = int(os.environ.get("RELAY_PORT", "8100"))
TUNNEL_DIR = WORKDIR / "tunnel"


def log(*args):
    print(time.strftime("%H:%M:%S"), *args, flush=True)


# --- question set -> simple-ars YAML -------------------------------------

def yaml_str(value) -> str:
    return json.dumps(str(value), ensure_ascii=False)


def build_yaml(title, subtitle, language, code, questions, audience="named", theme=None) -> str:
    """Render a space question set as a simple-ars YAML question file.

    Space answers are 0-based; YAML answers are 1-based. A final
    scoreboard is appended for named audiences unless the set already
    ends with one.
    """
    lines = [f"title: {yaml_str(title)}"]
    if subtitle:
        lines.append(f"subtitle: {yaml_str(subtitle)}")
    if code:
        lines.append(f"code: {yaml_str(code)}")
    lines.append(f"language: {language}")
    lines.append(f"audience: {audience}")
    if theme and any(theme.get(k) for k in ("accent", "background", "text", "font")):
        lines.append("")
        lines.append("theme:")
        for k in ("accent", "background", "text"):
            if theme.get(k):
                lines.append(f"  {k}: {yaml_str(theme[k])}")
        if theme.get("font") and theme["font"] != "sans":
            lines.append(f"  font: {theme['font']}")
    lines.append("")
    lines.append("questions:")
    seen = set()
    for i, q in enumerate(questions):
        qid = re.sub(r"[^a-z0-9-]", "-", str(q.get("slug") or q.get("id") or f"q{i+1}").lower()).strip("-")[:40] or f"q{i+1}"
        base, n = qid, 2
        while qid in seen:
            qid = f"{base}-{n}"; n += 1
        seen.add(qid)
        lines.append(f"  - id: {qid}")
        lines.append(f"    type: {q['type']}")
        lines.append(f"    title: {yaml_str(q['title'])}")
        if q.get("subtitle"):
            lines.append(f"    subtitle: {yaml_str(q['subtitle'])}")
        if q["type"] == "choice":
            opts = ", ".join(yaml_str(o) for o in q["options"])
            lines.append(f"    options: [{opts}]")
            if q.get("answer") is not None:
                lines.append(f"    answer: {int(q['answer']) + 1}")  # YAML is 1-based
        if q["type"] == "text" and q.get("sort_answers"):
            lines.append(f"    sort_answers: {yaml_str(q['sort_answers'])}")
        if q["type"] != "scoreboard" and q.get("hide_results"):
            lines.append("    hide_results: true")
        if q["type"] != "scoreboard":
            read = q.get("read_time_sec", q.get("readTimeSec"))
            tl = q.get("time_limit_sec") or q.get("timeLimitSec") or 0
            if read is not None and tl:
                # [read, answer]: quick-fire, or speed round when read == 0
                lines.append(f"    time_limit: [{max(0, min(60, int(read)))}, {max(5, min(600, int(tl)))}]")
            elif tl:
                lines.append(f"    time_limit: {max(5, min(600, int(tl)))}")
    if audience == "named" and (not questions or questions[-1].get("type") != "scoreboard"):
        lines += ["  - id: final-scoreboard", "    type: scoreboard",
                  f"    title: {yaml_str('排行榜')}"]
    return "\n".join(lines) + "\n"


# --- request/status files (the hook interface) ----------------------------

def _write(name, obj):
    TUNNEL_DIR.mkdir(parents=True, exist_ok=True)
    tmp = TUNNEL_DIR / (name + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    tmp.rename(TUNNEL_DIR / name)  # atomic: hooks never read a partial file


def _read(name):
    try:
        return json.loads((TUNNEL_DIR / name).read_text(encoding="utf-8"))
    except Exception:
        return None


def tunnel_request(payload):
    title = payload.get("title") or "ARS"
    questions = payload.get("questions") or []
    if not questions:
        return {"ok": False, "error": "no questions"}
    yaml_text = build_yaml(title, payload.get("subtitle"),
                           payload.get("language") or "zh-TW",
                           payload.get("code"), questions,
                           audience=payload.get("audience") or "named",
                           theme=payload.get("theme"))
    TUNNEL_DIR.mkdir(parents=True, exist_ok=True)
    qpath = TUNNEL_DIR / "questions.yaml"
    qpath.write_text(yaml_text, encoding="utf-8")
    req = {"action": "start", "title": title, "yaml": str(qpath),
           "requested_at": time.time()}
    _write("request.json", req)
    _write("status.json", {"state": "starting", "title": title,
                           "requested_at": req["requested_at"]})
    return {"ok": True, "state": "starting"}


def tunnel_stop():
    _write("request.json", {"action": "stop", "requested_at": time.time()})
    _write("status.json", {"state": "stopping", "requested_at": time.time()})
    return {"ok": True, "state": "stopping"}


def ai_generate(payload):
    prompt = (payload.get("prompt") or "").strip()
    if not prompt:
        return 400, {"error": "prompt required"}
    images = []
    imgdir = TUNNEL_DIR / "ai-images"
    imgdir.mkdir(parents=True, exist_ok=True)
    for i, img in enumerate(payload.get("images") or []):
        ext = {"image/png": ".png", "image/jpeg": ".jpg",
               "image/webp": ".webp", "image/gif": ".gif",
               "application/pdf": ".pdf"}.get(img.get("mime"), ".png")
        name = f"ai-{int(time.time())}-{i}{ext}"
        (imgdir / name).write_bytes(base64.b64decode(img["base64"]))
        images.append(str(imgdir / name))
    _write("ai-request.json", {"prompt": prompt, "images": images,
                               "requested_at": time.time()})
    _write("ai-status.json", {"state": "generating", "requested_at": time.time()})
    return 200, {"ok": True, "state": "generating"}


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        raw = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _body(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        return json.loads(raw or b"{}")

    def do_GET(self):
        try:
            if self.path == "/healthz":
                return self._send(200, {"ok": True})
            if self.path == "/tunnel/status":
                return self._send(200, _read("status.json") or {"state": "idle"})
            if self.path == "/ai/status":
                return self._send(200, _read("ai-status.json") or {"state": "idle"})
            if self.path.startswith("/tunnel/download"):
                # Kept for completeness; the Muse space webview blocks blob
                # downloads, so report/zip are normally delivered in chat
                # via /tunnel/send-files instead.
                kind = parse_qs(urlparse(self.path).query).get("kind", [""])[0]
                status = _read("status.json") or {}
                target = status.get("report" if kind == "report" else "export")
                if not target:
                    return self._send(404, {"error": "no file"})
                path = Path(target).resolve()
                if not (str(path).startswith(str((WORKDIR / "exports").resolve()))
                        or str(path).startswith(str((WORKDIR / "runs").resolve()))):
                    return self._send(403, {"error": "forbidden"})
                if not path.is_file():
                    return self._send(404, {"error": "missing"})
                return self._send(200, {"filename": path.name,
                                        "base64": base64.b64encode(path.read_bytes()).decode()})
            return self._send(404, {"error": "not_found"})
        except Exception as e:
            return self._send(500, {"error": repr(e)})

    def do_POST(self):
        try:
            payload = self._body()
            if self.path == "/tunnel/request":
                return self._send(200, tunnel_request(payload))
            if self.path == "/tunnel/stop":
                return self._send(200, tunnel_stop())
            if self.path == "/tunnel/status":
                # worker reports session state (running/error/idle+files)
                _write("status.json", payload)
                return self._send(200, {"ok": True})
            if self.path == "/tunnel/send-files":
                status = _read("status.json") or {}
                if not status.get("report") and not status.get("export"):
                    return self._send(404, {"error": "no files"})
                _write("notify.json", {"action": "send-files",
                                       "report": status.get("report"),
                                       "export": status.get("export"),
                                       "requested_at": time.time()})
                return self._send(200, {"ok": True})
            if self.path == "/ai/generate":
                code, obj = ai_generate(payload)
                return self._send(code, obj)
            if self.path == "/ai/status":
                # worker reports generation result (done/error)
                _write("ai-status.json", payload)
                return self._send(200, {"ok": True})
            return self._send(404, {"error": "not_found"})
        except Exception as e:
            log("request error", self.path, repr(e))
            return self._send(500, {"error": repr(e)})

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    WORKDIR.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", RELAY_PORT), Handler)
    log(f"relay listening on 127.0.0.1:{RELAY_PORT}, workdir {WORKDIR}")
    server.serve_forever()
