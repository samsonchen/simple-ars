# Reference code — Simple-ARS Muse space

Verbatim copy of the proven, live baseline of the ARS 即時投票 Muse space (hosted mode, simple-ars issue #6), taken 2026-12-22 from the running installation.
Only packaging edits: secrets scrubbed (no real token, API key, presenter key or hostname anywhere here — `grep` before sharing) and home paths generalized
(bash scripts use `$HOME/workspace/ars-muse-space`; systemd units carry a marked `/home/<USER>` placeholder). Keep this baseline's behaviour as written;
adapt only machine-specific values (paths, placeholders). A behaviour change is a new feature to verify end-to-end.

All contracts (host object, space actions, shim/bridge/console endpoints, seeds, tunnel codes, language rules) are defined once in
[../specification.md](../specification.md) — not repeated here. Design: [../architecture.md](../architecture.md); installation:
[../build-procedure.md](../build-procedure.md); hosted behaviour: [../hosted-console.md](../hosted-console.md).

**Console bundle not included:** `console.js`, `console.css`, `css/`, `js/`, `i18n/`, `version.json` are the console's own static files — copy as-is,
unmodified, from the installed console's static folder into space `client/`, next to `host.js` (which imports `i18n/en.json`, `i18n/zh-TW.json`,
`i18n/engine.zh-TW.json`, `version.json` from it) or the page will not build/load.

## Files and install locations

| File | Install to | Notes |
|---|---|---|
| `shim.py` | `$HOME/workspace/ars-muse-space/shim.py` | systemd `ars-shim`, port 8100; space↔console bridge + `notify.d/`/`wake.json` delivery queue. Contract: specification.md. |
| `muse_ai_bridge.py` | `$HOME/workspace/ars-muse-space/muse_ai_bridge.py` | systemd `ars-bridge`, port 8200; queues AI requests in `ai-bridge/pending/`, returns `ai-bridge/done/` replies. Contract: specification.md. |
| `start_console.sh` | `$HOME/workspace/ars-muse-space/start_console.sh` | Agent-launched console, port 8300, executable. **Never systemd** (egress proxy credentials are identity-bound to the agent environment); keep its cleaned `NO_PROXY` (bracketed IPv6 entries crash the console gate check). |
| `repair.sh` | `$HOME/workspace/ars-muse-space/repair.sh` | Executable; reinstalls units, restarts console, verifies healthz. Run by the health/wake hooks. |
| `units/ars-shim.service` | `$HOME/workspace/ars-muse-space/units/` | Replace `/home/<USER>` placeholder first; `repair.sh` copies to `/etc/systemd/system/`. |
| `units/ars-bridge.service` | `$HOME/workspace/ars-muse-space/units/` | Same placeholder rule. |
| `host.js` | space `client/host.js` | Host shell logic; defines `window.SIMPLE_ARS_CONSOLE_HOST`, must load before `console.js`; next to copied bundle. |
| `index.html` | space `client/index.html` | Host shell only, around the copied bundle; keep load order and mobile bottom-bar inset. |
| `actions.ts` | space `server/src/actions.ts` | `hosted` + `savefile` actions forwarding verbatim to shim 127.0.0.1:8100. |
| `hooks/ars-ai-bridge.sh` | `~/hooks/scripts/ars-ai-bridge.sh` | Poll 5s, delivery main; wakes when an AI request is pending. |
| `hooks/ars-health.sh` | `~/hooks/scripts/ars-health.sh` | Poll 60s, delivery main; wakes when a health check fails. |
| `hooks/ars-send-files.sh` | `~/hooks/scripts/ars-send-files.sh` | Poll 5s, delivery main; wakes when `notify.d/` is non-empty. |
| `hooks/ars-wake.sh` | `~/hooks/scripts/ars-wake.sh` | Poll 5s, delivery main; wakes when shim reports console unreachable. |
| `hooks/prompts.md` | — (reference) | Prompt text, poll interval and delivery for each hook; register behaviour-identically. |
| `settings.example.json` | `$HOME/workspace/ars-muse-space/data/settings.json` | **Canonical seed** — copy, then adapt values for the teacher (tunnel, UI language); never add secrets. Field meanings: specification.md. |
| `env.example` | `$HOME/workspace/ars-muse-space/data/.env` (mode `0600`) | **Canonical seed** — AI bridge endpoint; real Pinggy token only via secure entry, never in this file, the space, or chat. |

Paths assume working directory `$HOME/workspace/ars-muse-space`; installing elsewhere means adapting every path consistently (scripts, units, hook prompts)
— the one adaptation this reference expects. Safe to adapt: install paths, unit placeholders, seed values per teacher. Not to modify: the copied console
bundle, console launch method, ports/contracts in specification.md, `host.js`-before-`console.js` load order, hook behaviour in `hooks/prompts.md`.
