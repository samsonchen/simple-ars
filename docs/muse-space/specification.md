# Specification

The sole home for the exact contracts of this setup, cross-checked against the code (`host.js`, `actions.ts`, `shim.py`, `muse_ai_bridge.py`,
`start_console.sh`, `repair.sh`) and simple-ars `docs/for-ai-agents.md` (versions in README.md, `api_version` 1). No endpoint is
listed that the code does not implement; console page-only endpoints beyond the stable subset below are not part of this contract and may change in any
release. For design rationale see [architecture.md](architecture.md), for installation [build-procedure.md](build-procedure.md), and for hosted-mode
behaviour [hosted-console.md](hosted-console.md); none of those restate these contracts.

## Host object

`host.js` defines `window.SIMPLE_ARS_CONSOLE_HOST` before `console.js` loads; the page makes no request, opens no tab and downloads no file except through
it.

```js
window.SIMPLE_ARS_CONSOLE_HOST = {
  request: async (method, path, body) => ({ status, data }),
  openUrl: (url) => {},
  saveFile: async ({ filename, mime, data }) => {},
  pollMs: 3000,
  maxFileBytes: 20 * 1024 * 1024,
  insets: { bottom: () => (window.innerWidth <= 768 ? 72 : 0) },
};
```

| Member | Contract |
|---|---|
| `request(method, path, body)` | Required. `method` `"GET"`/`"POST"`, `path` `"/api/…"` with query string, `body` a JSON-able object (POST only, `null` when none). Resolves `{status, data}` — console HTTP status and parsed JSON, verbatim. Transport failure resolves `{status: 0, data: {}}` (hosted-mode offline signal; page shows "the app may be restarting it" and keeps polling). Never rejects. |
| `openUrl(url)` | New tab (`window.open(url, "_blank", "noopener")`): public presenter, presenter QR, help pages. Exception: on mobile a presenter URL (path matching `/present`) shows the copy-link interstitial instead — copy link and back to console, no "open anyway"; `/present/qr` is rewritten to `/present` (query kept) so the teacher copies the presenter page, not the QR page ([architecture.md](architecture.md#mobile-presenter-link)). |
| `saveFile({filename, mime, data})` | Hands a file to the teacher; `data` is base64. Delivered to the main chat via the shim, **never a blob/anchor download**. Single-language toast: sent, or failed/try again. This host always provides it; without it the page would offer no downloads. |
| `pollMs` | `3000` — fastest state re-ask while something is going on (upstream default 3000, minimum 1000; every 5 s otherwise, nothing while hidden). |
| `maxFileBytes` | `20 * 1024 * 1024` (20 MB) — largest file `saveFile` takes; console refuses larger with `413 too_large` and the page names the limit. |
| `insets.bottom` | Function returning CSS pixels the Muse shell draws over the page bottom: `72` when `window.innerWidth <= 768`, else `0`; re-asked on resize/rotation so selection bar, messages and last line stay above it. (Upstream accepts 0–400, number or function.) |

`request` side effects beyond transport: tracks `settings.ui_language` from state answers and from a settings body being sent, to language host messages;
shows the permission-card hint when `POST /api/class/start` is sent and when an answer's tunnel code is `connection_blocked` (throttled 5 min), dismissing
it when `class.state` becomes `running` or `finished`. Sole exception to "everything through the host object": `host.js` intercepts exactly four relative
fetches — `i18n/en.json`, `i18n/zh-TW.json`, `i18n/engine.zh-TW.json`, `version.json` — answering from copies imported from the same bundle files; every
other fetch passes through untouched.

## Space actions

Two actions in `actions.ts`, both forwarding to the shim at `http://127.0.0.1:8100` with a 120 s timeout, payloads verbatim; no console logic is
reimplemented here.

- **`hosted`** — request `{method: "GET"|"POST", path: string (1–4000 chars), body?: unknown}`; forwards to shim `POST /hosted` as `{method, path, body:
  body ?? null}`; response `{status: number, data: unknown}`, the shim's `{status, data}` untouched. Shim unreachable → `{status: 0, data: {}}` (offline
  signal), not an action failure.
- **`savefile`** — request `{filename: string (1–255), mime: string (1–200), data: string}`; `data` base64, at most 40,000,000 chars (20 MB of bytes is ~28
  MB of base64; cap allows headroom, never truncates). Forwards to shim `POST /save-file`. Response `{ok: boolean, filename: string|null, error:
  string|null}`; `ok` requires shim 2xx and no `ok: false` in its body; on failure `error` is the shim's code or `http_<status>`, and `shim_unreachable`
  when the shim cannot be reached.

## Shim endpoints (127.0.0.1:8100)

`shim.py`, systemd unit `ars-shim`. JSON in, JSON out. Forwards to the console at `http://127.0.0.1:8300` with `X-Console: 1` and `Content-Type:
application/json`, 30 s timeout per call. Console unreachable → `502 {"error": "console_unreachable"}` and writes `wake.json` (`{"reason":
"console_unreachable", "detail", "at"}`, throttled to one write per 30 s) for the `ars-wake` hook.

| Endpoint | Request → response |
|---|---|
| `POST /hosted` | `{method, path, body}` → `{status, data}`: console status and parsed JSON verbatim; non-JSON console body → `data: {"error": "non_json", "detail": <first 500 chars>}`. |
| `POST /save-file` | `{filename, mime, data}` (`mime` accepted, unused; `data` base64) → `{ok: true, filename, sent_to_main_chat: true}` after writing the file and queueing delivery. |
| `GET /healthz` | `{"ok": true, "shim": true}`. |
| `GET /state` | Forwards `GET /api/state`; `api_version` ≠ 1 → `502 {"error": "api_version_mismatch", "api_version": <value>}`. On success removes `settings.presenter_key` (agent-facing path; the hosted path passes state verbatim because the page shows the key in Settings). |
| `GET /export?stem=<set id>` | Forwards `GET /api/export?stem=…` (binary), writes the file under `exports/` using the `Content-Disposition` filename (fallback `set.yaml`), queues delivery (`kind: "export"`), answers `{ok: true, filename, sent_to_main_chat: true}`. |
| `POST /send-results` | Reads state; collects existing `class.results.report`/`zip`; queues delivery (`kind: "results"`), answers `{ok: true, files: [<names>]}`. None: `409 {"error": "no_results", "results": …}`. |
| `POST` pass-through (`ALLOWED_POST`) | Exactly these paths forwarded unchanged, status and body as-is: `/api/settings`, `/api/sets/create`, `/api/import`, `/api/samples/add`, `/api/ai/propose`, `/api/ai/revise`, `/api/ai/accept`, `/api/ai/discard`, `/api/class/start`, `/api/class/stop`, `/api/ai/check`. |

Anything else: `404 {"error": "not_found"}`; non-JSON POST body: `400 {"error": "bad_json"}`. The last four rows are legacy/agent endpoints, not used by
the hosted page.

`POST /hosted` validation: `method` must be `GET`/`POST`; `path` must start with `/api/`, must not contain `://`, must not start with `/api//`; otherwise
`400 {"error": "bad_path"}`. Body forwarded only for `POST`. Notification side effects, each throttled to once per 300 s by a marker file and posted as a
`notify.d/` queue file (`kind: "permission"`): a `POST /api/class/start…` while `data/settings.json` has `"tunnel": "pinggy"` (free Pinggy), and any answer
whose `class.tunnel_status.code` is `connection_blocked`. The notice `message` is one language by `ui_language` in `data/settings.json` (`"zh-TW"` →
Traditional Chinese, otherwise English), never bilingual.

`POST /save-file` rules: filename reduced to basename, every character outside `[A-Za-z0-9._-]` and CJK (`\u4e00–\u9fff`) becomes `_`; invalid base64 →
`400 bad_base64`; decoded over 20 MB → `413 too_large`; written under `exports/`, Unix-timestamp-prefixed if the name is taken; queues `{"kind": "export",
"files": [<absolute path>], "at"}` for `ars-send-files`.

Delivery is a per-notification queue, never a shared file: each notification is one atomically-written `notify.d/<ms>-<rand>.json` (`{kind, …, at}`), so
two rapid deliveries (Download report, then Download results) both survive until `ars-send-files` (5 s poll) wakes; it delivers **every** queued file
oldest first, deleting each after delivery. Kinds: `export`/`results` (with `files`), `permission` (with `reason` and ready-to-post `message`).

## AI bridge endpoints (127.0.0.1:8200)

`muse_ai_bridge.py`, systemd unit `ars-bridge`. Loopback only, no authentication (unreachable outside the VM, never tunneled). OpenAI-compatible, exactly
three routes: `GET /healthz` and `GET /v1/models` both answer `{"ok": true, "data": [{"id": "muse"}]}`; `POST /v1/chat/completions` is queue-and-wait
(below). Any other path: `404 {"error": "not_found"}`; non-JSON body: `400 {"error": "bad_json"}`.

1. Request JSON written verbatim to `ai-bridge/pending/<id>.json` (temp file + rename; `<id>` 16 hex chars), so the hook never reads a partial request.
2. Bridge polls once a second for `ai-bridge/done/<id>.txt`, up to **280 s**; the `ars-ai-bridge` hook (5 s poll) wakes a Muse worker, which reads the
   pending request and writes reply text to the done file.
3. Success: both queue files deleted; standard completion `{"id", "object": "chat.completion", "model": "muse", "choices": [{"index": 0, "message":
   {"role": "assistant", "content": <reply text>}, "finish_reason": "stop"}]}`.
4. Timeout: pending file removed (no later worker answers a dead request); `504 {"error": {"message": "Muse worker timeout"}}`. On bridge start, leftover
   `pending/`/`done/` files are cleared for the same reason; the worker never deletes queue files.

Non-streaming (one JSON answer whatever the request asks), always model `muse`, interprets nothing in the request; prompts, attachments and reply format
are between console and Muse worker.

## Console API: the stable subset

Base `http://127.0.0.1:8300`. Guard rules for every request, else `403 {"error": "forbidden"}`: `Host` must be `127.0.0.1:8300` or `localhost:8300`, with
port (a proxy changing `Host` is refused — one more reason the shim, not a proxy, carries traffic); state-changing requests (every method except GET/HEAD)
need `X-Console: 1`, `Content-Type: application/json` and a JSON body (`{}` when nothing to send); unknown body fields → `400 bad_request`, bodies over 120
MB → `413 too_large`; no cookies, no CORS headers, no WebSockets. Errors are JSON `{"error": "<code>", "detail": "<English text>", …}` — use `error`,
`detail` may change. Unknown path `404 not_found`, malformed `400 bad_request`, unexpected fault `500 internal`. Ignore unknown fields and codes.

| Endpoint | Contract summary |
|---|---|
| `GET /api/healthz` | `{"ok", "app": "simple-ars-console", "version", "core_version", "core_ok"}`. `core_ok` must be `true` (versions in README.md; build verifies it before going further). |
| `GET /api/state` | Everything polled: `api_version` (1), `versions`, `settings` (seed fields plus `presenter_key`), `agent_mode`, `allowed_tunnels`, `pinggy_token_set`, `presenter_key_set`, `cloudflared`, `ai` (`state`/`chosen`/`available`/`picked`/`wanted`), `sets` (`stem`/`title`/`name`/`folder`/`locked`), `class`, `public_url`, `url_generation`, `tunnel_status`, `warnings`, `proposal`, `recovery`, plus page fields `report`/`update`/`ai_env`. Republish audience/presenter links when `url_generation` or `public_url` changes. |
| `POST /api/settings` | Only fields to change: `ui_language`, `ai`, `tunnel`, `pinggy_token` (write-only, `""` removes), `public_url`, `public_port`, `engine_port`, `update_check`, `presenter_key` (`""` = random each class), `allow_cloudflared_download`. Answers settings plus `pinggy_token_set`/`presenter_key_set`. Errors: `400 bad_request` (incl. setting `agent_mode`/`allowed_tunnels` — seed-only), `400 bad_key`, `400 token_invalid`, `400 tunnel_not_allowed`; nothing saved on error. Tunnel/port/AI changes apply at next class start. |
| `POST /api/settings/ai-env` | Writes `SIMPLE_ARS_AI_*` keys from any of `{base_url, api_key, model, sort_model, timeout, reasoning_effort}` (`""` removes) → `{"ok": true, "key_set"}`; follow with `POST /api/ai/check`. (Here values are seeded and the page shows AI read-only; endpoint remains in contract.) |
| `POST /api/ai/check` | `{}` re-tests the AIs → `{"ok": true}`; `state.ai.state` is `checking` until `done`. |
| `POST /api/sets/create` | `{"title", "language": "en"\|"zh-TW"\|"bilingual" (default bilingual), "folder" (default top)}` → `{"stem"}`. |
| `POST /api/import` | `{"filename": "<name>.yaml"\|".yml"\|".zip", "data": <base64>, "folder"?}` → `{"stem", "check": {"ok","errors","warnings","pictures"}, "had_comments"}`. A set with errors is still imported (`check.ok` false; start then answers `set_has_errors`). Errors: `400 import_refused`, `400 bad_request`, `404 not_found`, `409 sets_dir_missing`, `409 sets_dir_busy`. |
| `GET /api/export?stem=<set id>` | File itself with `Content-Disposition`: `.yaml` (`application/x-yaml`) if the set uses no picture/logo files, else `.zip` (`application/zip`) of file plus exactly the files it uses. `404 set_not_found`. Hosted page uses the `as=json` form below. |
| `POST /api/samples/add` | `{"language": "en"\|"zh-TW"}` copies sample sets into `Samples`/`範例題組` → `{"added", "skipped", "failed", "folder"}`. `409 no_samples` when core samples not found (install must be editable from the clone, [build-procedure.md](build-procedure.md) §2). |
| `POST /api/ai/propose` | `{"mode": "create"\|"modify", "prompt", "target"? (required for modify), "attachments"?}` → `{"ok": true}`, background work; poll `state.proposal` (`idle`/`working`/`ready`/`error`, with `summary`, `set`, `check`, `error` when ready). |
| `POST /api/ai/revise` | `{"prompt", "attachments"?}` — another round on the ready proposal; on failure the earlier proposal stays `ready`. |
| `POST /api/ai/accept` | `{"folder"?}` saves proposal (new set, or over target with backup) → `{"stem"}`. |
| `POST /api/ai/discard` | `{}` drops proposal → `{"ok": true}` (`409 busy` while working). |
| `POST /api/class/start` | `{"stem"}` → `{"ok": true}`; engine starts in background, poll `class.state`: `starting` → `checking` → `running`, or `error`. Errors: `404 set_not_found`; 409 `ai_checking`, `class_running`, `set_has_errors`, `set_unreadable`, `port_busy`, `no_public_url`, `no_tunnel_config`, `tunnel_config_bad`, `sets_dir_busy`, `tunnel_not_allowed`, `cloudflared_missing`, `token_missing`. A tunnel start can take a minute or more. |
| `POST /api/class/stop` | `{}` → `{"ok": true}` (`409 no_class`). Engine stops as with Ctrl-C (results saved), then report and results zip are made; `class.state` is `stopping` throughout — minutes with an AI summary — then `finished`. |
| `GET /api/runs` | `{"runs": […], "busy", "last"}`; each run: `run_dir`, `started_at`, `title`, `answered`, `stopped`, `running`, `report`, folder `name`, `status` (`running`/`no_answers`/`did_not_stop`/`report_ready`/`no_report`). |
| `POST /api/support/logs` | Agent-facing (hosted About sends the teacher to the agent): support zip in the data folder with secrets such as the Pinggy token removed → `{name, path}`; hand the file to the teacher. |

`class` in state: `state` (`idle`/`starting`/`checking`/`running`/`stopping`/`finished`/`error`), `set`, `tunnel`, `ai`, `started_at` (ISO), `attempt`,
`progress`, `audience_url` (null until running), `presenter_url` (local, with key), `presenter_remote_url`, `presenter_remote_qr_url`, `public_url`, `gate`
(`ok`/`none`/`no_post`/null), `error`, `tunnel_status`, `results` (`{"run_dir", "report", "zip", "report_error"}`; report `ars_report_<run>.pdf`, or
`.html` when no Chromium-family browser is found; zip `results_<run>.zip` of the CSVs, null when nothing answered). AI proposal attachments: PDF and
pictures (PNG, JPEG, WebP, GIF, BMP, TIFF, HEIF), ≤ 4 per request, ≤ 20 MB each, ≤ 20 pages per PDF, ≤ 30 pages total. Proposal errors (409 unless shown):
`ai_checking`, `no_ai`, `busy`, `attachments_need_claude`, `bad_attachment`, `needs_pdf`, `too_many_pages`, `proposal_error`, `no_proposal`, `set_locked`,
`413 too_large`, `404 set_not_found`.

### Hosted JSON forms

What the hosted bundle calls through `request` (binary bodies cannot cross the space actions); also usable without the page:

| Endpoint | Contract |
|---|---|
| `GET /api/sets/picture?stem=<set id>&path=<path>&as=json[&max_px=N]` | `{"mime", "data"}` base64. |
| `GET /api/ai/proposal/picture?path=<path>&as=json[&max_px=N]` | `{"mime", "data"}` base64. |
| `GET /api/export?stem=<set id>&as=json[&max_bytes=N]` | `{"filename", "mime", "data"}` base64. |
| `POST /api/runs/file` | `{"name": "<run folder name>", "what": "report"\|"zip", "max_bytes": N}` (optional, default 20 MB) → `{"filename", "mime", "data"}`. Errors: `404 no_run`, `404 not_found` (no report/CSVs yet), `413 too_large` with `"reason": "limit"`, `"vars": {"size": "20 MB"}`. |

With `max_px` (16–4096) a larger picture returns a smaller still copy — PNG, or JPEG without transparency; animated GIF shows first frame. Hosted page asks
thumbnails ≤ 480 px, once per picture per visit, never in the state poll. Downloads (export, report, results zip) go to `saveFile`; over `maxFileBytes` the
console answers `413 too_large` and the page names the limit.

### `api_version` mismatch

`api_version` is 1; it rises only on incompatible change to a documented request/answer (new fields, endpoints, codes do not raise it). Two guards: shim
`GET /state` refuses `502 api_version_mismatch`; the hosted page, comparing state `api_version` with its bundle `version.json`, shows a notice and does not
start classes (all else works) until the space bundle is from the installed console. A different console version alone only shows the notice.

## Seeds

Canonical seed contents live only in [`reference/settings.example.json`](reference/settings.example.json) and
[`reference/env.example`](reference/env.example) — copy those files, do not transcribe values from here. This section defines what the fields mean and the
rules around them; installation steps are in [build-procedure.md](build-procedure.md) §3.

**`settings.json`** (data dir `~/workspace/ars-muse-space/data`, written before first start; console never replaces an existing file with defaults, reads
it only at start — change settings through the API while running; holds no secret):

| Field | Meaning of the seeded value |
|---|---|
| `ui_language` | Console language, and language of tunnel/warning messages in state. (`"en"` or `null` = page asks; teacher can switch in Settings.) |
| `ai` | The OpenAI-compatible AI — here the Muse bridge. In agent mode only the seeded AI is checked at start, so no other AI service is ever called. |
| `tunnel` | **Free Pinggy is the default**: no account, no token, works on first start. (`pinggy-pro`/`named` are later, agent-assisted options.) |
| `allowed_tunnels` | Only tunnels the console accepts and page offers (`named`, `pinggy`, `pinggy-pro`). `quick` excluded — agent mode exists for VMs where some tunnels are blocked; only tunnels verified here are offered. `public_url`/`none` excluded — audience cannot reach the VM. `POST /api/settings` outside the list → `400 tunnel_not_allowed` with the list, nothing saved. |
| `agent_mode` | No downloads at start, update check off whatever `update_check` says, only seeded AI checked. Also passed as `--agent-mode` on every launch, so it holds even if the file is edited. Cannot change via API (`400 bad_request`). |
| `allow_cloudflared_download` | Console never downloads `cloudflared`; `named` therefore requires the agent to install it first (on `PATH` or `<data-dir>/bin/cloudflared`), else start refused `409 cloudflared_missing`. Pinggy downloads nothing. Read at start only. |
| `update_check` | No GitHub update check (agent mode forces it off; seed says so explicitly); teacher never sees version notices. |
| `engine_port` | Engine's fixed port for `pinggy`/`pinggy-pro`/`named` classes, same every class; busy port refuses start (`409 port_busy`). Hidden in hosted Settings. |

Left at defaults: `public_url` (`""`), `tunnel_config` (`""` — agent-set only when a named tunnel is installed; not settable via API), `public_port` (8000,
unused while `public_url` not allowed), `sets_dir` (`""` = `<data-dir>/sets`), `open_folder` (leave out). Missing field → default; wrong value → default
(wrong `tunnel`/`allowed_tunnels` also logs); unknown field kept and ignored with one log line. Seeded `tunnel` outside `allowed_tunnels` falls back to
first allowed tunnel with a `tunnel_not_allowed` warning until a tunnel is chosen via API; file itself unchanged.

**`.env`** (same data dir, mode **`0600`**; group/other-readable raises `env_readable` warning; one `KEY=value` per line; console reads it each time it
needs a value and rewrites only the line it changes). Seeded keys point the console at the bridge: base URL is the bridge (loopback-only, needs no key),
model is required with `openai` and the bridge always answers as it, timeout is set above the bridge's 280 s queue wait (console default 60 s would give up
first), and the API key is a non-credential placeholder the bridge ignores — required because the console's AI detection refuses `openai` when the key is
empty. No external AI credential exists in this setup. Optional keys, added only if the teacher adopts that option:

| Key | Meaning |
|---|---|
| `SIMPLE_ARS_PINGGY_TOKEN` | Pinggy Pro token. Only here (or a real environment variable at console start, which wins) — never in `settings.json`. Passed to engine in its environment, never on a command line; never returned by API (state says only `pinggy_token_set`). |
| `SIMPLE_ARS_PRESENTER_KEY` | Fixed presenter key (4–200 printable ASCII, no spaces). Unset: new random key each class. The one secret state carries (`settings.presenter_key`, presenter links). |
| `SIMPLE_ARS_AI_SORT_MODEL` | Model for `sort_answers` and report summary; empty = `SIMPLE_ARS_AI_MODEL`. Not seeded. |
| `SIMPLE_ARS_AI_REASONING_EFFORT` | `openai` only: `low`/`medium`/`high`. Not seeded. |

## Tunnel status codes

`tunnel_status` in state is `null` or `{"code", "message"}` (message in `ui_language`): last tunnel problem of the current class, or reason the last start
was refused. Clears when the class runs with a working address, when the tunnel reports `ok` again, and at next class start. `class.tunnel_status` is the
same object while a class has one. A refused start also answers the code as the HTTP error (`409`, `"reason": "tunnel"`).

| Code | When | Class | What to do |
|---|---|---|---|
| `token_missing` | Pinggy Pro chosen, no token | refused at start (409) | Teacher pastes token into Settings only — never ask for it in chat, never send it yourself; console stores it in `.env`. Then start again. |
| `token_invalid` | Pinggy did not accept token (also `POST /api/settings` answer for a value failing the check) | ends | Teacher copies token again from Pinggy dashboard and re-pastes into Settings only — never in chat; don't retry same value. |
| `connection_blocked` | ssh could not reach Pinggy on port 443 | at start: retried ≤ 3 times; later: keeps running, retries | In this VM usually a Muse permission card waiting (free Pinggy's random port). Approve widest scope; check proxy. Host hint and main-chat notice exist for this code. |
| `gate_failed_none` | Public address did not answer | at start: retried ≤ 3; after address change: keeps running | Retry later, or choose another tunnel. |
| `gate_failed_no_post` | GET works through address, POST bodies don't come back | as above | Something between tunnel and engine blocks POST: choose another tunnel/network. |
| `session_expired` | Pinggy Free session ended after 60 minutes | keeps running, reconnects | Nothing to fix; wait for `url_generation` to change, then republish links (console page does). |
| `ssh_missing` | No `ssh`/`ssh-keygen` | ends | Install OpenSSH client, or choose another tunnel. |
| `cloudflared_missing` | Named tunnel, no cloudflared, download not allowed | refused at start (409) | Agent installs cloudflared (PATH or `<data-dir>/bin/`); download stays off. |
| `tunnel_not_allowed` | Chosen tunnel outside `allowed_tunnels` | refused at start (409) | Choose `named`, `pinggy` or `pinggy-pro`. |

Start-ending codes (`token_missing`, `token_invalid`, `ssh_missing`, `cloudflared_missing`) are not retried; ignore unknown codes, show `message`. `warnings` (until fixed): `tunnel_not_allowed` (seed outside allow-list; first allowed in use — set via API or fix file), `env_readable` (`chmod 600`).

## Security rules

- **Loopback only.** Shim 8100, bridge 8200, console 8300, engine 8000 bind `127.0.0.1`. **Never tunnel shim, bridge or console**; only engine 8000, only
  while a class runs, audience reaching only engine voting/presenter pages.
- **Shim is an allow-list, not a proxy.** `POST /hosted` forwards only `GET`/`POST` under `/api/` (no scheme, no `//`) to the fixed console address; legacy
  pass-through only the eleven `ALLOWED_POST` paths. The space cannot reach any other local service.
- **Console guard** as above (loopback `Host` with port; `X-Console: 1` + JSON for changes; 120 MB cap; no cookies/CORS/WebSockets). Shim adds `X-Console`
  itself — page never holds a credential.
- **Secrets only in `.env`, mode `0600`.** Pinggy token/presenter key never in `settings.json`, logs, support zip or API answers — except presenter key in
  `settings.presenter_key`, `POST /api/settings` answer, and presenter links. Treat state answers as secret. Token write-only (only `pinggy_token_set`
  reported; pasted Pinggy dashboard command cut down to token before storing).
- **Agent-mode invariants unchangeable from the page:** `agent_mode`/`allowed_tunnels` via API → `400 bad_request`; `tunnel_config` not settable via API at
  all; no downloads at start, no update check, only seeded AI tested — class start makes no network call except tunnel and its public-link check.
- **File delivery contained:** `save-file` sanitises filename to safe basename, caps decoded size at 20 MB, writes only under `exports/`; import refuses
  unsafe zips (`import_refused`), writing nothing on refusal.
- **Console launch context is a security boundary:** console runs in the agent environment (egress proxy credentials are identity-bound), never under
  systemd; environment carries clean `NO_PROXY=127.0.0.1,localhost` and the proxy variables engine/tunnel inherit. See [architecture.md](architecture.md).

## Language rules

- **Host messages are single-language.** Everything `host.js` says (save toast, presenter interstitial, permission hint), the shim's main-chat permission
  notice, and the console's tunnel/warning messages follow the teacher's `ui_language` (`en`/`zh-TW`) in that one language only, never bilingual.
- Host language resolution, in order: console `#language` menu value; last `settings.ui_language` seen in a state answer or settings body being sent; after
  a state answer, the document language the console set; before that, browser language (Chinese → `zh-TW`, else `en`), matching console first-load
  fallback. Switching language while the permission hint is shown redraws it in the new language.
- **People named by role:** presenter is 講者, audience is 聽眾 in Chinese; "presenter"/"audience" in English — never guests or students (a class may be a
  talk, meeting or workshop). Presenter key is 講者金鑰 in Chinese, as on the presenter page.

## File formats

Native simple-ars formats; the space invents none. Question set YAML (`.yaml`/`.yml`); import also accepts `.zip` (question file plus pictures/logos it uses, at the paths written in the file), export returns `.yaml` alone or that `.zip`, which import takes back. Set pictures PNG/JPEG/GIF (animated as-is; thumbnails still copies as above). Report `ars_report_<run>.pdf` (`.html` without Chromium-family browser); results `results_<run>.zip` of CSVs; run folder `<data-dir>/runs/<YYYYMMDD-HHMMSS>/` (`questions/questions.yaml` + pictures, `events.jsonl`, `state.json`, `run.lock` while running, report/zip after stop); bundle `version.json` `{"console": "X.Y.Z", "api_version": 1}`.
