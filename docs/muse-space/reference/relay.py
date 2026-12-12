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

Endpoints include POST /yaml/export / /yaml/import / /yaml/send converting
between a space question set and simple-ars YAML (PyYAML, a simple-ars
dependency — run this with the instance venv's python, as
ars-relay.service does). The relay deliberately has no QR endpoint:
student QR/join code belong on the original presenter first page,
not in the Muse space.

Stdlib only otherwise. Run:  python3 relay.py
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


def build_yaml(title, subtitle, language, code, questions, audience="named", theme=None, append_scoreboard=True) -> str:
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
    if theme and (any(theme.get(k) for k in ("accent", "background", "text")) or theme.get("font") not in (None, "", "sans")):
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
        # sort_answers is text ("" = default); normalize defensively —
        # a space that stored boolean false must not emit `sort_answers: "False"`.
        sort_answers = q.get("sort_answers")
        if q["type"] == "text" and isinstance(sort_answers, str) and sort_answers:
            lines.append(f"    sort_answers: {yaml_str(sort_answers)}")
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
    if append_scoreboard and audience == "named" and (not questions or questions[-1].get("type") != "scoreboard"):
        lines += ["  - id: final-scoreboard", "    type: scoreboard",
                  f"    title: {yaml_str('Leaderboard' if language == 'en' else '排行榜')}"]
    return "\n".join(lines) + "\n"


_LANGUAGES = ("en", "zh-TW", "bilingual")
_AUDIENCES = ("anonymous", "named")
_QUESTION_TYPES = ("choice", "text", "scoreboard")
_TOP_KEYS = {"title", "subtitle", "code", "language", "audience", "theme", "questions"}
_QUESTION_KEYS = {"id", "type", "title", "subtitle", "options", "answer",
                  "hide_results", "sort_answers", "time_limit"}
_THEME_KEYS = {"accent", "background", "text", "font", "logo"}


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _clean_slug(value, fallback):
    slug = re.sub(r"[^a-z0-9-]", "-", str(value or "").lower()).strip("-")[:40].strip("-")
    return slug or fallback


def _normalize_code(value):
    """Return a zero-padded 4-digit code, or '' when unset.

    The YAML importer passes the raw scalar text here, so an unquoted
    0520 is preserved instead of being read by YAML 1.1 as octal 336.
    """
    if value is None or value == "":
        return ""
    code = str(value).strip()
    if not code.isdigit() or len(code) > 4:
        raise ValueError("code must be 1-4 digits (quote it in YAML, e.g. code: \"0520\")")
    return code.zfill(4)


def _validate_theme(theme, warnings, *, for_export=False):
    if theme is None:
        theme = {}
    if not isinstance(theme, dict):
        raise ValueError("theme must be a mapping")
    for key in sorted(set(theme) - _THEME_KEYS):
        warnings.append(f"unknown theme key ignored: theme.{key}")
    if theme.get("logo"):
        if for_export:
            raise ValueError("theme.logo is not supported in the Muse space")
        warnings.append("theme.logo is not supported in the Muse space and was dropped")
    out = {}
    for key in ("accent", "background", "text"):
        value = theme.get(key) or ""
        if not isinstance(value, str) or (value and not re.fullmatch(r"#[0-9a-fA-F]{6}", value)):
            raise ValueError(f"theme.{key} must be a #rrggbb color")
        out[key] = value
    font = theme.get("font") or "sans"
    if font not in ("sans", "serif", "rounded"):
        raise ValueError("theme.font must be sans, serif, or rounded")
    out["font"] = font
    return out


def _validate_time_limit(value, label):
    """YAML time_limit -> (readTimeSec, timeLimitSec), with validation."""
    if value is None:
        return None, 0
    if _is_int(value):
        if not 5 <= value <= 600:
            raise ValueError(f"{label}.time_limit must be 5-600 seconds")
        return None, value
    if isinstance(value, list) and len(value) == 2 and all(_is_int(v) for v in value):
        read, answer = value
        if not 0 <= read <= 60 or not 5 <= answer <= 600:
            raise ValueError(f"{label}.time_limit must be [read 0-60, answer 5-600]")
        return read, answer
    raise ValueError(f"{label}.time_limit must be seconds or [read, answer]")


def parse_yaml_set(text):
    """simple-ars YAML -> (space set dict, warnings).

    Raises ValueError with a teacher-readable message. Missing
    language/audience use simple-ars defaults (bilingual/anonymous),
    not the space UI defaults, so importing a talk cannot silently
    turn it into a named party game. YAML answers are 1-based (or the
    exact option text); space answers are 0-based.
    """
    import yaml  # PyYAML ships with simple-ars (venv python)
    if not isinstance(text, str) or not text.strip():
        raise ValueError("missing YAML text")
    try:
        data = yaml.safe_load(text)
        root = yaml.compose(text)
    except Exception as e:
        raise ValueError(f"YAML parse error: {e}")
    if not isinstance(data, dict):
        raise ValueError("YAML must be a mapping with title and questions")
    warnings = [f"unknown key ignored: {key}" for key in sorted(set(data) - _TOP_KEYS)]
    title = data.get("title")
    if not isinstance(title, str) or not title.strip() or len(title) > 200:
        raise ValueError("title is required and must be 1-200 characters")
    subtitle = data.get("subtitle") or ""
    if not isinstance(subtitle, str) or len(subtitle) > 200:
        raise ValueError("subtitle must be at most 200 characters")
    language = data.get("language") or "bilingual"
    if language not in _LANGUAGES:
        raise ValueError("language must be en, zh-TW, or bilingual")
    audience = data.get("audience") or "anonymous"
    if audience not in _AUDIENCES:
        raise ValueError("audience must be anonymous or named")

    # safe_load has already applied YAML 1.1 octal rules to an unquoted
    # code such as 0520. Recover the raw scalar from the node tree.
    raw_code = data.get("code")
    if root is not None and hasattr(root, "value") and isinstance(root.value, list):
        for key_node, value_node in root.value:
            if getattr(key_node, "value", None) == "code":
                if not hasattr(value_node, "value") or isinstance(value_node.value, list):
                    raise ValueError("code must be a quoted 4-digit string")
                raw_code = value_node.value
                break
    code = _normalize_code(raw_code)
    theme = _validate_theme(data.get("theme"), warnings)

    qs = data.get("questions")
    if not isinstance(qs, list) or not qs:
        raise ValueError("missing questions")
    if len(qs) > 200:
        raise ValueError("at most 200 questions are supported")
    questions, seen_slugs = [], set()
    for index, q in enumerate(qs, 1):
        label = f"questions[{index}]"
        if not isinstance(q, dict):
            raise ValueError(f"{label} must be a mapping")
        warnings.extend(f"unknown key ignored: {label}.{key}"
                        for key in sorted(set(q) - _QUESTION_KEYS))
        qtype = q.get("type")
        if qtype not in _QUESTION_TYPES:
            raise ValueError(f"{label}.type must be choice, text, or scoreboard")
        qtitle = q.get("title")
        if not isinstance(qtitle, str) or not qtitle.strip():
            raise ValueError(f"{label}.title is required")
        qsubtitle = q.get("subtitle") or ""
        if not isinstance(qsubtitle, str):
            raise ValueError(f"{label}.subtitle must be text")
        slug = _clean_slug(q.get("id"), f"q{index}")
        if slug in seen_slugs:
            base, n = slug, 2
            while slug in seen_slugs:
                slug = f"{base}-{n}"; n += 1
            warnings.append(f"duplicate question id renamed: {base} -> {slug}")
        seen_slugs.add(slug)

        if qtype == "scoreboard":
            if audience != "named":
                raise ValueError("scoreboard questions require audience: named")
            for key in ("options", "answer", "hide_results", "sort_answers", "time_limit"):
                if q.get(key) not in (None, "", [], False):
                    raise ValueError(f"{label}.{key} is not allowed on a scoreboard")
            questions.append({"slug": slug, "type": qtype, "title": qtitle,
                              "subtitle": qsubtitle, "options": [], "answer": None,
                              "hideResults": False, "sortAnswers": "",
                              "readTimeSec": None, "timeLimitSec": 0})
            continue

        options = q.get("options") or []
        answer = q.get("answer")
        if qtype == "choice":
            if (not isinstance(options, list) or not 2 <= len(options) <= 8
                    or any(not isinstance(o, str) or not o.strip() or len(o) > 80 for o in options)):
                raise ValueError(f"{label}.options must contain 2-8 non-empty options")
            if answer is not None:
                if _is_int(answer):
                    if not 1 <= answer <= len(options):
                        raise ValueError(f"{label}.answer is out of range for {len(options)} options")
                    answer -= 1
                elif isinstance(answer, str) and answer in options:
                    answer = options.index(answer)
                else:
                    raise ValueError(f"{label}.answer must be 1-{len(options)} or an exact option")
        else:  # text
            if options:
                raise ValueError(f"{label}.options is only allowed on choice questions")
            if answer is not None:
                raise ValueError(f"{label}.answer is only allowed on choice questions")
            options = []
        hide = q.get("hide_results", False)
        if not isinstance(hide, bool):
            raise ValueError(f"{label}.hide_results must be true or false")
        sort_answers = q.get("sort_answers") or ""
        if sort_answers and qtype != "text":
            raise ValueError(f"{label}.sort_answers is only allowed on text questions")
        if not isinstance(sort_answers, str) or len(sort_answers) > 200:
            raise ValueError(f"{label}.sort_answers must be text up to 200 characters")
        read, time_limit = _validate_time_limit(q.get("time_limit"), label)
        if read == 0 and time_limit < 10:
            warnings.append(f"{label} is a speed round with under 10 seconds to answer")
        questions.append({"slug": slug, "type": qtype, "title": qtitle,
                          "subtitle": qsubtitle, "options": options, "answer": answer,
                          "hideResults": hide, "sortAnswers": sort_answers,
                          "readTimeSec": read, "timeLimitSec": time_limit})
    return ({"name": title, "subtitle": subtitle, "code": code,
             "language": language, "audience": audience, "theme": theme,
             "questions": questions}, warnings)


def export_yaml(payload):
    """Validate a space set payload and render faithful simple-ars YAML.

    Unlike a tunnel session, export does not append a scoreboard.
    Missing language/audience use simple-ars defaults. Raises
    ValueError; the HTTP layer turns that into 400 {error}.
    """
    if not isinstance(payload, dict):
        raise ValueError("set payload must be an object")
    title = payload.get("name") or payload.get("title")
    if not isinstance(title, str) or not title.strip() or len(title) > 200:
        raise ValueError("title is required and must be 1-200 characters")
    subtitle = payload.get("subtitle") or ""
    if not isinstance(subtitle, str) or len(subtitle) > 200:
        raise ValueError("subtitle must be at most 200 characters")
    language = payload.get("language") or "bilingual"
    if language not in _LANGUAGES:
        raise ValueError("language must be en, zh-TW, or bilingual")
    audience = payload.get("audience") or "anonymous"
    if audience not in _AUDIENCES:
        raise ValueError("audience must be anonymous or named")
    code = _normalize_code(payload.get("code"))
    theme = _validate_theme(payload.get("theme"), [], for_export=True)
    raw_questions = payload.get("questions")
    if not isinstance(raw_questions, list) or not raw_questions:
        raise ValueError("no questions")
    if len(raw_questions) > 200:
        raise ValueError("at most 200 questions are supported")
    questions = []
    for index, q in enumerate(raw_questions, 1):
        label = f"questions[{index}]"
        if not isinstance(q, dict):
            raise ValueError(f"{label} must be an object")
        qtype = q.get("type")
        if qtype not in _QUESTION_TYPES:
            raise ValueError(f"{label}.type must be choice, text, or scoreboard")
        qtitle = q.get("title")
        if not isinstance(qtitle, str) or not qtitle.strip():
            raise ValueError(f"{label}.title is required")
        options = q.get("options") or []
        answer = q.get("answer")
        if qtype == "scoreboard" and audience != "named":
            raise ValueError("scoreboard questions require audience: named")
        if qtype == "choice":
            if (not isinstance(options, list) or not 2 <= len(options) <= 8
                    or any(not isinstance(o, str) or not o.strip() or len(o) > 80 for o in options)):
                raise ValueError(f"{label}.options must contain 2-8 non-empty options")
            if answer is not None and (not _is_int(answer) or not 0 <= answer < len(options)):
                raise ValueError(f"{label}.answer is out of range for {len(options)} options")
        elif options or answer is not None:
            raise ValueError(f"{label}.options/answer are only allowed on choice questions")
        sort_answers = q.get("sortAnswers", q.get("sort_answers"))
        if not isinstance(sort_answers, str):
            sort_answers = ""  # defensive: older spaces stored boolean false
        if sort_answers and qtype != "text":
            raise ValueError(f"{label}.sortAnswers is only allowed on text questions")
        read = q.get("readTimeSec", q.get("read_time_sec"))
        time_limit = q.get("timeLimitSec", q.get("time_limit_sec")) or 0
        if qtype == "scoreboard":
            read, time_limit = None, 0
        elif read is None:
            if not _is_int(time_limit) or not (time_limit == 0 or 5 <= time_limit <= 600):
                raise ValueError(f"{label}.timeLimitSec must be 0 or 5-600")
        elif not _is_int(read) or not 0 <= read <= 60 or not _is_int(time_limit) or not 5 <= time_limit <= 600:
            raise ValueError(f"{label} timing must be read 0-60 and answer 5-600")
        questions.append({"slug": q.get("slug"), "type": qtype, "title": qtitle,
                          "subtitle": q.get("subtitle") or "", "options": options,
                          "answer": answer, "hide_results": bool(q.get("hideResults", q.get("hide_results"))),
                          "sort_answers": sort_answers, "read_time_sec": read,
                          "time_limit_sec": time_limit})
    return build_yaml(title, subtitle, language, code or None, questions,
                      audience=audience, theme=theme, append_scoreboard=False)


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



def _preserved_proposal(status):
    """Last good proposal carried through generating/error so a failed
    revision never loses it. Accepts a proposal_ready status or one
    already carrying preserved_proposal."""
    if not isinstance(status, dict):
        return None
    if isinstance(status.get("preserved_proposal"), dict) and status["preserved_proposal"].get("proposal_yaml"):
        return status["preserved_proposal"]
    if status.get("proposal_yaml"):
        keys = ("mode", "target_set_id", "target_set_name", "set_name",
                "question_count", "summary", "proposal_yaml", "revision_round")
        return {k: status.get(k) for k in keys}
    return None


def ai_generate(payload):
    prompt = (payload.get("prompt") or "").strip() if isinstance(payload.get("prompt"), str) else ""
    if not prompt:
        return 400, {"error": "prompt required"}
    attachments = payload.get("images") or []
    if not isinstance(attachments, list) or len(attachments) > 4:
        return 400, {"error": "at most 4 attachments"}
    decoded = []
    for img in attachments:
        if not isinstance(img, dict):
            return 400, {"error": "attachment must be an object"}
        ext = {"image/png": ".png", "image/jpeg": ".jpg",
               "image/webp": ".webp", "image/gif": ".gif",
               "application/pdf": ".pdf"}.get(img.get("mime"))
        if not ext:
            return 400, {"error": f"unsupported attachment type: {img.get('mime')}"}
        try:
            raw = base64.b64decode(img.get("base64") or "", validate=True)
        except Exception:
            return 400, {"error": "attachment is not valid base64"}
        limit = 20 * 1024 * 1024 if ext == ".pdf" else 5 * 1024 * 1024
        if len(raw) > limit:
            return 400, {"error": f"attachment too large (max {limit // (1024 * 1024)} MB)"}
        decoded.append((ext, raw))
    images = []
    imgdir = TUNNEL_DIR / "ai-images"
    imgdir.mkdir(parents=True, exist_ok=True)
    for i, (ext, raw) in enumerate(decoded):
        name = f"ai-{int(time.time())}-{i}{ext}"
        (imgdir / name).write_bytes(raw)
        images.append(str(imgdir / name))
    mode = payload.get("mode") or "create"
    if mode not in ("create", "modify"):
        return 400, {"error": "mode must be create or modify"}
    target_set_id = payload.get("target_set_id")
    base_yaml = payload.get("base_yaml") or ""
    if mode == "modify" and (target_set_id is None or not isinstance(base_yaml, str) or not base_yaml.strip()):
        return 400, {"error": "modify requires target_set_id and base_yaml"}
    revision = bool(payload.get("revision"))
    if revision and not (isinstance(base_yaml, str) and base_yaml.strip()):
        return 400, {"error": "revision requires base_yaml (current proposal)"}
    try:
        revision_round = int(payload.get("revision_round") or (2 if revision else 1))
    except (TypeError, ValueError):
        return 400, {"error": "revision_round must be an integer"}
    request = {"prompt": prompt, "images": images, "mode": mode,
               "revision": revision, "revision_round": revision_round,
               "requested_at": time.time()}
    status = {"state": "generating", "mode": mode, "revision": revision,
              "revision_round": revision_round,
              "requested_at": request["requested_at"]}
    if base_yaml:
        # create revision: base is the current proposal; modify (first
        # or later round): base is the target set / current proposal
        request["base_yaml"] = base_yaml
    if mode == "modify":
        request.update({"target_set_id": target_set_id,
                        "target_set_name": payload.get("target_set_name") or ""})
        status.update({"target_set_id": target_set_id,
                       "target_set_name": payload.get("target_set_name") or ""})
    if revision:
        preserved = _preserved_proposal(_read("ai-status.json") or {})
        if preserved:
            status["preserved_proposal"] = preserved
    _write("ai-request.json", request)
    _write("ai-status.json", status)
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
                status = _read("ai-status.json") or {"state": "idle"}
                if status.get("state") == "proposal_ready" and status.get("proposal_yaml"):
                    try:
                        proposal_set, warnings = parse_yaml_set(status["proposal_yaml"])
                        status = {**status, "proposal_set": proposal_set,
                                  "warnings": warnings}
                    except ValueError as e:
                        status = {**status, "state": "error",
                                  "error": f"invalid proposal YAML: {e}"}
                preserved = _preserved_proposal(status)
                if preserved and status.get("state") in ("generating", "error"):
                    status = {**status, "preserved_proposal": preserved}
                    try:
                        pset, pwarn = parse_yaml_set(preserved["proposal_yaml"])
                        status["preserved_proposal_set"] = pset
                        status["preserved_warnings"] = pwarn
                    except ValueError:
                        pass
                return self._send(200, status)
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
                if not (path.is_relative_to((WORKDIR / "exports").resolve())
                        or path.is_relative_to((WORKDIR / "runs").resolve())):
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
            if self.path == "/yaml/send":
                if not isinstance(payload.get("yaml"), str) or not payload["yaml"].strip():
                    return self._send(400, {"error": "yaml required"})
                # Basename only, and strip leading dots/spaces so a name
                # like ../evil cannot become a hidden ..evil.yaml.
                name = str(payload.get("filename") or "questions.yaml").replace("\\", "/")
                name = name.rsplit("/", 1)[-1].strip().lstrip(". ").strip()
                if not name:
                    name = "questions.yaml"
                if not name.lower().endswith((".yaml", ".yml")):
                    name += ".yaml"
                outdir = WORKDIR / "exports"; outdir.mkdir(exist_ok=True)
                path = outdir / name
                path.write_text(payload.get("yaml") or "", encoding="utf-8")
                _write("notify.json", {"action": "send-files",
                    "yaml": str(path), "requested_at": time.time()})
                return self._send(200, {"ok": True, "filename": name})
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
                notify = {"action": "send-files",
                          "report": status.get("report"),
                          "export": status.get("export"),
                          "requested_at": time.time()}
                # Carry why there is no PDF (no votes / report error) so
                # the delivery message can say it plainly on resend too.
                for key in ("report_error", "report_skipped_reason"):
                    if status.get(key):
                        notify[key] = status[key]
                _write("notify.json", notify)
                return self._send(200, {"ok": True})
            if self.path == "/yaml/export":
                try:
                    return self._send(200, {"yaml": export_yaml(payload)})
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
            if self.path == "/yaml/import":
                try:
                    question_set, warnings = parse_yaml_set(payload.get("yaml") or "")
                    return self._send(200, {"set": question_set, "warnings": warnings})
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
            if self.path == "/ai/generate":
                code, obj = ai_generate(payload)
                return self._send(code, obj)
            if self.path == "/ai/status":
                # worker reports generation result (proposal_ready/error);
                # it must never import/apply the proposal itself. On
                # error, preserve the last good proposal (and mode/target)
                # so the teacher can still accept it or retry.
                if payload.get("state") == "error":
                    preserved = _preserved_proposal(_read("ai-status.json") or {})
                    if preserved:
                        payload = {**payload, "preserved_proposal": preserved}
                        for k in ("mode", "target_set_id", "target_set_name"):
                            if payload.get(k) is None:
                                payload[k] = preserved.get(k)
                _write("ai-status.json", payload)
                return self._send(200, {"ok": True})
            if self.path == "/ai/discard":
                _write("ai-status.json", {"state": "idle",
                                          "discarded_at": time.time()})
                return self._send(200, {"ok": True, "state": "idle"})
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
