#!/usr/bin/env python3
"""Muse AI bridge: a local OpenAI-compatible endpoint for simple-ars.

simple-ars 1.2.0 --ai openai POSTs grouping prompts to
{SIMPLE_ARS_AI_BASE_URL}/chat/completions. Point it at this bridge
(http://127.0.0.1:8200/v1) and the prompt is queued as a file under
ai-bridge/; a Muse hook wakes a Muse worker, which reads the prompt,
produces the JSON result, and writes the response file. The bridge then
returns it in OpenAI chat-completions format. No external API key: the
model doing the grouping is Muse itself.

Student answers inside prompts are untrusted data; the worker is
instructed to only produce the grouping JSON.
"""
import json
import os
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "ai-bridge"
PENDING = ROOT / "pending"
DONE = ROOT / "done"
PORT = int(os.environ.get("MUSE_AI_BRIDGE_PORT", "8200"))
WAIT_SECS = float(os.environ.get("MUSE_AI_BRIDGE_WAIT", "280"))


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        raw = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path in ("/healthz", "/v1/healthz"):
            return self._send(200, {"ok": True})
        return self._send(404, {"error": {"message": "not found"}})

    def do_POST(self):
        if not self.path.rstrip("/").endswith("/chat/completions"):
            return self._send(404, {"error": {"message": "not found"}})
        try:
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length) or b"{}")
            prompt = body["messages"][0]["content"]
        except Exception as e:
            return self._send(400, {"error": {"message": f"bad request: {e}"}})
        req_id = uuid.uuid4().hex[:16]
        PENDING.mkdir(parents=True, exist_ok=True)
        DONE.mkdir(parents=True, exist_ok=True)
        req = {"id": req_id, "model": body.get("model"), "prompt": prompt,
               "created_at": time.time()}
        tmp = PENDING / f"{req_id}.json.tmp"
        tmp.write_text(json.dumps(req, ensure_ascii=False), encoding="utf-8")
        tmp.rename(PENDING / f"{req_id}.json")
        deadline = time.time() + WAIT_SECS
        resp_path = DONE / f"{req_id}.txt"
        while time.time() < deadline:
            if resp_path.exists():
                content = resp_path.read_text(encoding="utf-8")
                (PENDING / f"{req_id}.json").unlink(missing_ok=True)
                resp_path.unlink(missing_ok=True)
                return self._send(200, {
                    "id": f"chatcmpl-{req_id}", "object": "chat.completion",
                    "model": body.get("model") or "muse",
                    "choices": [{"index": 0, "finish_reason": "stop",
                                 "message": {"role": "assistant", "content": content}}],
                    "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
                })
            time.sleep(0.5)
        (PENDING / f"{req_id}.json").unlink(missing_ok=True)
        return self._send(504, {"error": {"message": "Muse AI bridge timed out waiting for Muse"}})

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    PENDING.mkdir(parents=True, exist_ok=True)
    DONE.mkdir(parents=True, exist_ok=True)
    print(f"muse ai bridge on 127.0.0.1:{PORT}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
