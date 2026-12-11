# Build procedure: Simple-ARS on Muse Space

For the Muse agent building this system from scratch. Work stage by
stage; **verify each stage before building on it** (checklist at the
end of each stage). The reference implementations in `reference/` are
the proven baseline — copy them, then adapt paths/names as needed.
Read `architecture.md` first, especially the platform constraints:
most steps below exist because a simpler approach was tested and
failed.

Ask the teacher only when a real choice is needed (UI language is
already decided by which prompt they pasted). Everything else has a
sensible default below; state what you chose instead of asking.

## Stage 0 — Verify platform assumptions

Before writing anything, confirm on this VM:

- [ ] Python ≥ 3.12 available (`python3 --version`); simple-ars needs 3.12.
- [ ] Egress proxy env present in agent shells (`https_proxy` set).
- [ ] `systemctl` works and you can install units to
      `/etc/systemd/system/` (they will be wiped on VM replacement —
      that is expected; Stage 3 handles it).
- [ ] Hooks can be created/enabled, and a hook script can poll a
      file every 5 s and wake a worker.
- [ ] Fullstack space actions can HTTP to `127.0.0.1` (verify after
      Stage 5 with a status action; if blocked, stop and report —
      the architecture depends on it).
- [ ] `pdftoppm` available (scanned-PDF rendering for AI question generation).

If any assumption fails, adapt the mechanism while preserving the
contracts in `specification.md`, and tell the teacher what changed.

## Stage 1 — Clone simple-ars and install the venv

```bash
mkdir -p ~/workspace/ars-muse-space/{questions,runs,exports,backups,tunnel}
cd ~/workspace/ars-muse-space
git clone https://github.com/samsonchen/simple-ars
python3 -m venv venv
./venv/bin/pip install -e ./simple-ars weasyprint
./venv/bin/simple-ars --version   # expect >= 1.2.1
```

simple-ars must be ≥ 1.2.1 (`--ai openai` provider + localhost
proxy fix). If the clone is older, pull. `weasyprint` is for report
PDF rendering (VM Chrome cannot print — architecture.md).

Verify:
- [ ] `./venv/bin/simple-ars --check simple-ars/questions/sample.yaml`
      prints `OK: ...` with no warnings.
- [ ] `./venv/bin/simple-ars-report --help` works.

## Stage 2 — Place the reference code

Copy from `reference/` into the canonical layout:

```
reference/relay.py            -> ~/workspace/ars-muse-space/relay/relay.py
reference/ars-relay.service   -> ~/workspace/ars-muse-space/relay/ars-relay.service
reference/launch_tunnel.py    -> ~/workspace/ars-muse-space/launch_tunnel.py
reference/tunnel_session.py   -> ~/workspace/ars-muse-space/tunnel_session.py
reference/proxy_connect.py    -> ~/workspace/ars-muse-space/proxy_connect.py
reference/muse_ai_bridge.py   -> ~/workspace/ars-muse-space/muse_ai_bridge.py
reference/muse-ai-bridge.service -> ~/workspace/ars-muse-space/muse-ai-bridge.service
reference/hooks/ars-*.sh      -> ~/hooks/scripts/
```

Edit the two `.service` files: replace `/home/USER` with the real
home directory. In `launch_tunnel.py`, set `DEFAULT_YAML` if you want
a different default question file (only used for manual runs).

Verify:
- [ ] `python3 -m py_compile` passes on every `.py` file.
- [ ] Relay smoke test on a spare port:
      `RELAY_PORT=18100 python3 relay/relay.py &` then
      `curl --noproxy '*' http://127.0.0.1:18100/healthz` → `{"ok": true}`;
      POST a small `/tunnel/request` and run
      `./venv/bin/simple-ars --check tunnel/questions.yaml` → OK.
      Kill the test instance.

## Stage 3 — systemd services + health hook

```bash
sudo cp relay/ars-relay.service muse-ai-bridge.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now ars-relay muse-ai-bridge
curl --noproxy '*' http://127.0.0.1:8100/healthz   # {"ok": true}
curl --noproxy '*' http://127.0.0.1:8200/healthz   # {"ok": true}
```

Then create and enable the `ars-relay-health` hook (script +
prompt in `reference/hooks/HOOKS.md`). This is not optional: VM
replacement wipes `/etc/systemd/system/*.service`, and the health
hook is what reinstalls them from the workspace copies. Dry-run the
hook script first (healthy → silent), then enable.

Verify:
- [ ] Both healthz endpoints answer.
- [ ] `systemctl is-enabled ars-relay muse-ai-bridge` → enabled.
- [ ] Health hook enabled; dry-run silent while healthy.

## Stage 4 — Hooks

Create and enable all five hooks from `reference/hooks/HOOKS.md`
(script path, poll interval, worker prompt). Adapt the prompts'
language to the teacher's UI language where they produce
teacher-visible messages; keep the safety instructions verbatim in
substance (untrusted student answers, silent routine grouping,
always notify on send-files).

Order matters little, but `ars-ai-bridge` must exist before the
first engine start or grouping calls will time out.

Verify each hook: dry-run with no trigger present → silent.
- [ ] `ars-tunnel-request`, `ars-ai-bridge`, `ars-ai-questions`,
      `ars-send-files`, `ars-relay-health` all enabled.

## Stage 5 — The Muse space

Create a fullstack space (name it in the UI language, e.g.
「ARS 即時投票」or "ARS Live Voting") implementing
`specification.md` §2:

- Question-set management with the full schema (§1), validation,
  JSON import/export round-trip.
- Start-class card + tunnel panel with 3 s status polling, QR,
  code, links, AI-ready, expiry countdown, stop, send-files button.
- AI generation panel: prompt textarea, ≤4 image/PDF attachments
  with previews and size limits, generate button, status polling.
- Relay base `http://127.0.0.1:8100` hardcoded. No settings page,
  no Apps Script anything, no in-space presenter screen, no blob
  download buttons.
- Seed one small sample set in the UI language so the teacher can
  test immediately.

**Back up question sets before every later space edit**
(`backups/sets-<date>.json`) and verify contents after — a space
edit once wiped the sets table despite a success report.

Verify:
- [ ] Space status action reaches the relay (proves space runtime →
      localhost HTTP works).
- [ ] Create/edit/import/export a set exercising every field;
      export → re-import round-trips.
- [ ] Validation blocks: non-4-digit code, scoreboard + anonymous.

## Stage 6 — make-ars-questions skill

Install the repo's skill as a Muse custom skill and append the
Muse adaptation:

```bash
cp -r simple-ars/.claude/skills/make-ars-questions ~/workspace/custom-skills/
```

Append to its `SKILL.md` an adaptation section stating: the
question creator is the ARS space; the four settings map to space
set fields; after the teacher agrees to the summary, import via the
space `importset` action, verify with `listsets`, write YAML under
`~/workspace/ars-muse-space/questions/`, run
`venv/bin/simple-ars --check` until clean; closing instructions
point to the space tunnel button, not laptop commands. (Exact text
used in the reference build is summarized in HOOKS.md's
ars-ai-questions prompt; the in-space AI panel uses describe-it
mode, chat use can use the full four-settings flow.)

Verify:
- [ ] Skill is discoverable; a chat request like "make me a quiz
      about X" follows the skill flow.

## Stage 7 — End-to-end verification (do all of these live)

1. **Tunnel start**: from the space, start the sample set. Expect
   `running` in ~25–60 s with code, QR, links, `ai_ready: true`.
   If the presenter URL contains `dashboard.pinggy.io`, the URL
   regex regressed — see pitfalls.
2. **Vote**: join from a phone (or fetch the audience page), answer
   a choice question and a text question. Confirm counts, fastest,
   scoreboard in the original presenter UI.
3. **AI grouping**: submit several synonymous text answers
   (e.g. math / Maths / 音樂 / music). Expect merged terms +
   themes within ~15 s, no screening page on the phone.
4. **Stop + report**: stop from the space. Expect report PDF +
   CSV zip delivered in chat within ~1 min, status back to idle,
   port 8000 free.
5. **AI generation (prompt)**: generate a small set from a prompt;
   expect it imported and `--check`-clean.
6. **AI generation (PDF)**: generate from an uploaded PDF (test a
   scanned/image PDF too if possible).
7. **Send-files resend**: press the space button; files arrive
   again in chat.
8. **Health hook**: `sudo systemctl stop muse-ai-bridge`, wait for
   the health poll (or run the hook), confirm repair. (Mind the
   1-hour wake cooldown when testing repeatedly.)

Report results to the teacher honestly, including anything that
could only be verified partially (e.g. phone join).

## Pitfalls table

| Symptom | Cause | Fix |
|---|---|---|
| Cloudflare Quick Tunnel TLS/403 errors | Egress proxy blocks `api.trycloudflare.com` | Expected. Use Pinggy; don't retry Cloudflare |
| Students see a Pinggy warning page | Free **HTTP** tunnel screening | Use raw TCP tunnel `tcp@a.pinggy.io` (launcher default). `X-Pinggy-No-Screen` cannot fix it for phones |
| Presenter link goes to `dashboard.pinggy.io` | URL regex matched SSH banner | Require `tcp://host:port` or `*.pinggy.link/net` |
| Tunnel launch fails from daemon/cron | No proxy credentials under systemd | Launch only from hook-woken workers; never store proxy creds in files |
| `nc -x` ProxyCommand fails | OpenBSD nc rejects proxy auth | Use `proxy_connect.py` (reads env, creds never in argv) |
| Relay/bridge "service not found" | VM replacement wiped units | Health hook reinstalls from workspace copies; check hook enabled |
| Download button does nothing | Space webview blocks blob downloads | Deliver files in chat (send-files flow) |
| Report is HTML, no PDF | VM Chrome can't print headless | WeasyPrint render in `tunnel_session.make_report` |
| AI grouping raw / `ai_available` stuck | Bridge down, hook missing, or simple-ars < 1.2.1 NO_PROXY crash | Check `:8200/healthz`, `ars-ai-bridge` hook, engine version; clean `NO_PROXY` |
| Grouping call cancelled | Presenter moved on during ~7–17 s AI latency | Normal; final Stop pass covers all answers |
| Session dies mid-class at ~60 min | Free Pinggy cap | Restart session (new URL/code), or Pinggy Pro token |
| Question sets vanished after space edit | Builder migration bug | Restore from `backups/sets-*.json`; always back up before edits |
| Duplicate file delivery in chat | notify.json rewritten / hook refired | Harmless; hooks wake once per mtime — check for double writes if frequent |
| Engine port 8000 in use | Previous session not killed | `tunnel_session.kill_existing()` pkills launcher/engine/ssh; check for orphans |

## Future-proofing / version drift

Muse's platform (hooks, spaces, systemd handling, proxy, webview)
will change. This system was built against the platform as observed
on 2026-12-11/12. Treat the pieces as follows:

- **Contracts are stable, mechanisms are replaceable.**
  `specification.md` (space actions, relay API, JSON files, schema
  mapping, security rules) is the architecture. The reference code
  in `reference/` is a **proven baseline, not a frozen
  requirement**: copy it to get a working system fast, then adapt
  freely where the platform now offers something better.
- **Re-verify assumptions before building on them.** Stage 0 and
  the per-stage checklists exist for this. In particular re-test:
  tunnel service reachability through the proxy, Pinggy screening
  behavior, space→localhost HTTP, webview download behavior, VM
  replacement effects on systemd, and hook wake semantics. A
  constraint that no longer holds should simplify the design, not
  be cargo-culted.
- **Prefer platform-native features when they supersede a
  workaround.** Examples: if spaces gain native file download,
  restore download buttons and retire chat delivery; if Muse
  gains native public ingress/tunnelling, replace Pinggy; if hooks
  gain richer triggers, replace mtime polling; if simple-ars gains
  a native Muse AI provider, retire the bridge. Keep the
  specification contracts so components can be swapped one at a
  time.
- **Track upstream simple-ars.** The system depends on: `--ai
  openai` with `SIMPLE_ARS_AI_*` env vars, `--public-url`,
  presenter/audience log lines (`Presenter Remote:`, `Audience:`,
  `Code:`, `AI grouping ready`) parsed by `tunnel_session.py`, YAML
  schema, and `simple-ars-report`. If log wording or flags change,
  update the parser/launcher and re-run Stage 7. Pin the tested
  version in your report to the teacher.
- **When something breaks after a platform upgrade**, check in
  this order: healthz endpoints → hook enablement/logs → relay
  status files → `tunnel/session.log` → space action errors. Most
  failures announce which layer changed.
