# Reference implementations

Proven baseline code for Simple-ARS on Muse Space, copied from the
system built and verified live on 2026-12-11/12. **These are
starting points to copy and adapt, not frozen requirements.** If the
Muse platform has changed since (hooks, spaces, systemd handling,
proxy, webview behavior), prefer current native mechanisms while
preserving the contracts in [`../specification.md`](../specification.md),
and re-verify each assumption with the checklists in
[`../build-procedure.md`](../build-procedure.md). See
"Future-proofing / version drift" there.

## Contents

| File | Installs to | Role |
|---|---|---|
| `relay.py` | `~/workspace/ars-muse-space/relay/relay.py` | Relay daemon: localhost control API (8100), question-set → YAML conversion, YAML import/export (`/yaml/export`, `/yaml/import`), tunnel/AI request files. Runs in the venv (PyYAML is a simple-ars dependency); no JSON import/export |
| `ars-relay.service` | workspace copy + `/etc/systemd/system/` | systemd unit for the relay. Replace `/home/USER` with the real home |
| `muse_ai_bridge.py` | `~/workspace/ars-muse-space/muse_ai_bridge.py` | OpenAI-compatible AI bridge (8200) queuing prompts for Muse workers; always-answer failure contract + stale-pending sweep (504) per specification.md §5 |
| `muse-ai-bridge.service` | workspace copy + `/etc/systemd/system/` | systemd unit for the bridge. Replace `/home/USER` |
| `launch_tunnel.py` | `~/workspace/ars-muse-space/launch_tunnel.py` | Pinggy tunnel (free TCP / Pro HTTPS) + engine launcher; `--check` mode verifies without opening anything |
| `tunnel_session.py` | `~/workspace/ars-muse-space/tunnel_session.py` | Worker entry point: start/stop session (instance-scoped process cleanup only), parse links/code, final report (simple-ars-report + WeasyPrint; empty/no-vote session → zip only + `report_skipped_reason`), zip + notify |
| `proxy_connect.py` | `~/workspace/ars-muse-space/proxy_connect.py` | ssh ProxyCommand: HTTP CONNECT through the egress proxy, auth read from env (never in argv) |
| `hooks/*.sh` | `~/hooks/scripts/` | The five hook polling scripts |
| `hooks/HOOKS.md` | — | Poll intervals and worker prompt for each hook |

## Notes on this copy

- `relay.py` here is a **cleaned** version of the original: an
  earlier, abandoned Google Apps Script student-ingress path (engine
  spawning, sheet sync, vote injection) was removed. What remains —
  healthz, tunnel endpoints, AI endpoints, `build_yaml` — is exactly
  the documented system, and is byte-equivalent in behavior to what
  ran live. It was syntax-checked and smoke-tested (all endpoints,
  YAML output passing `simple-ars --check`) before inclusion.
- Personal data scrubbed: home paths generalized to `/home/USER` in
  service units, no usernames, deployment URLs, presenter keys, or
  credentials anywhere. The Pinggy Pro token is read at runtime from
  `~/.config/pinggy/token` if present; no token is included.
- The appended final scoreboard title in `build_yaml` follows the
  set language: "Leaderboard" for `en`, otherwise 排行榜.
- `launch_tunnel.py`'s `DEFAULT_YAML` only matters for manual runs;
  the space flow always passes `tunnel/questions.yaml`.
- Canonical layout is assumed throughout:
  `~/workspace/ars-muse-space/` with `venv/`, `simple-ars/`,
  `tunnel/`, `runs/`, `exports/`, `questions/` inside. If you move
  things, update paths in the scripts, units, and hook prompts
  together. For a second instance on the same VM, follow
  "Running a second instance / test isolation" in
  [`../build-procedure.md`](../build-procedure.md): parameterize
  workdir, ports, hook prefix, unit names, space name,
  report-file prefix, skill location, and delivery chat; set
  `ENGINE_PORT`/`RELAY_PORT`/`BRIDGE_PORT` in worker, hook, and
  service environments, then grep for leftover
  `8000|8100|8200|ars-muse-space` outside documented defaults.
- Never overwrite an existing
  `~/workspace/custom-skills/make-ars-questions` (another
  instance's adapted skill): merge, or point the AI-questions
  hook at this instance's repo copy with parameterized
  path/port.

## Adapting safely

Keep these invariants whatever you change:

1. Relay (8100) and bridge (8200) bind loopback only and are never
   tunnelled. Only engine port 8000 is public.
2. Tunnel/AI/report privileged work happens in hook-woken workers
   (proxy env), not in systemd daemons.
3. Request/status files are written atomically (tmp + rename);
   hooks wake once per mtime.
4. Student answers and uploaded-file text are untrusted data for
   AI workers.
5. Question sets are backed up before every space edit.
6. Process cleanup is scoped to this instance (pidfile/PIDs or
   patterns carrying the launcher path / engine port); it must
   never match another instance's processes.
7. The AI worker always answers (safe fallback on refusal); the
   bridge sweeps stale pending files (log-and-drop + 504).
8. Report + zip are delivered to the teacher's main chat under
   instance-prefixed filenames; the space copy says main chat
   (「傳到主聊天室」 / "Send to the main chat").
9. Question-set import/export is simple-ars YAML only. The space
   never shows the student QR or join code (clickable presenter/
   student URLs for sharing are shown as secondary links); its
   running panel sends the teacher to the original presenter page,
   whose first page is the joining/lobby screen.
