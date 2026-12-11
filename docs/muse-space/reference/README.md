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
| `relay.py` | `~/workspace/ars-muse-space/relay/relay.py` | Relay daemon: localhost control API (8100), question-set → YAML conversion, tunnel/AI request files. Stdlib only |
| `ars-relay.service` | workspace copy + `/etc/systemd/system/` | systemd unit for the relay. Replace `/home/USER` with the real home |
| `muse_ai_bridge.py` | `~/workspace/ars-muse-space/muse_ai_bridge.py` | OpenAI-compatible AI bridge (8200) queuing prompts for Muse workers |
| `muse-ai-bridge.service` | workspace copy + `/etc/systemd/system/` | systemd unit for the bridge. Replace `/home/USER` |
| `launch_tunnel.py` | `~/workspace/ars-muse-space/launch_tunnel.py` | Pinggy tunnel (free TCP / Pro HTTPS) + engine launcher; `--check` mode verifies without opening anything |
| `tunnel_session.py` | `~/workspace/ars-muse-space/tunnel_session.py` | Worker entry point: start/stop session, parse links/code, final report (simple-ars-report + WeasyPrint), zip + notify |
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
- The appended final scoreboard title in `build_yaml` is 排行榜
  (zh-TW build). For an English UI, change it to "Leaderboard".
- `launch_tunnel.py`'s `DEFAULT_YAML` only matters for manual runs;
  the space flow always passes `tunnel/questions.yaml`.
- Canonical layout is assumed throughout:
  `~/workspace/ars-muse-space/` with `venv/`, `simple-ars/`,
  `tunnel/`, `runs/`, `exports/`, `questions/` inside. If you move
  things, update paths in the scripts, units, and hook prompts
  together.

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
