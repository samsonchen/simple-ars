# Building the Simple-ARS Muse space

Step-by-step procedure for a Muse agent building the ARS space for one teacher, from scratch, in
that teacher's Muse VM, in hosted mode: the space shows the console's own page, byte-identical, and
only supplies the transport plus three small local services. Never reimplement question-set, tunnel,
class, AI-proposal, or report logic in the space, shim, or chat.

This file is the only home for the build steps. Background lives elsewhere — link, don't repeat:
[README.md](README.md) (overview, version table), [architecture.md](architecture.md),
[specification.md](specification.md) (contracts, seeds, endpoints, tunnel codes),
[hosted-console.md](hosted-console.md), [reference/README.md](reference/README.md) (provenance,
install map). Upstream `docs/for-ai-agents.md` ("The console for agents", "Seeding `settings.json`
and `.env`", "Tunnel status and warnings", "The local API", "Hosted mode") wins on console
behaviour; this procedure wins on Muse choices (ports, launch, hooks, permission cards).

Working directory everywhere below: `~/workspace/ars-muse-space/`. Everything durable lives there
(clone, venv, data, reference code, unit copies, exports) so it survives VM replacement; only
systemd units and processes do not.

## 0. Permission cards: aim for zero — no connection tests during the build

**Do not test any connection during the build.** Do not start a class or a tunnel (Pinggy Free/Pro,
Cloudflare named), run the public-link/gate check, or probe Pinggy, Cloudflare, or any public URL.
No external AI test either — there is no external AI; the §9 bridge check is localhost-only and is
the only AI check. Each such test can raise a Muse permission card, and on free Pinggy (new random
port each session) it buys nothing for the teacher's first class anyway.

Verification is local-only (§9). The only cards that may appear are unavoidable install/system ones
(clone, pip, systemd units, hooks, space creation): announce each first and tell the teacher to
approve the widest scope offered. If a card times out, name that leg **unverified** — never pass a
leg because it probably would have passed. Never promise the cards are gone; on free Pinggy they are
not (§10).

## 1. Prerequisites

Check, don't assume; fix what's missing in the first approval batch:

- Muse VM with shell, `git`, Python 3.12+ with `venv`, `ssh`/`ssh-keygen` (Pinggy runs through
  system `ssh`); outbound network via the VM egress proxy, present in the agent environment (drives
  §6).
- Ports 8000 (engine), 8100 (shim), 8200 (AI bridge), 8300 (console) free on `127.0.0.1`.
- Teacher's UI language, `en` or `zh-TW`: decides `ui_language`, the space title, and every
  host-side message (toasts, overlays, hints, reports) — that one language only, never bilingual.
- No accounts, keys, or tokens needed to build: no external AI key (Muse is the AI, via the bridge),
  no Pinggy token (free Pinggy is the default; Pro is a later extra, §11). Never ask the teacher to
  paste a password, token, or key into chat.

## 2. Clone and install (editable — required)

```bash
cd ~/workspace
git clone https://github.com/samsonchen/simple-ars ars-muse-space/simple-ars
cd ars-muse-space
python3 -m venv venv
./venv/bin/pip install -e ./simple-ars -e ./simple-ars/console
```

- **Editable (`-e`) install of both packages is required**: samples and Write-with-AI rules are read
  from the clone; non-editable loses them (`no_samples`, AI proposals `error`).
- **Never `pip install simple-ars` from PyPI** — core, console, samples, rules, and bundle must be
  one revision from the clone.
- Install the latest release, then verify: `./venv/bin/simple-ars-console --help` runs. The
  [README.md](README.md) table is "tested with" — newer core/console are fine; stop only if
  `core_ok` is not `true` or `api_version` is not `1` (README table). Report installed versions
  at handover; don't copy version numbers into other documents.

## 3. Seed `settings.json` and `.env` before first start

Seed both files **before the console's first start** — it never replaces an existing file with
defaults and reads `settings.json` only at start, so seeding first makes the first open already
correct. Copy the canonical seeds; do not retype or "improve" them:

```bash
mkdir -p data
cp simple-ars/docs/muse-space/reference/settings.example.json data/settings.json
cp simple-ars/docs/muse-space/reference/env.example data/.env
chmod 600 data/.env
```

Then exactly one edit: `ui_language` in `data/settings.json` = the teacher's language. The rest
stays as seeded (rationale: [specification.md](specification.md), "Seeded `settings.json`" / "Seeded
`.env`"): agent mode (no downloads/update check, so start makes no network calls), AI via the local
bridge, Pinggy Free default (no account/token; costs at §10), only tunnels that work from this VM,
no `cloudflared` self-download.

**Token rule:** at build time `.env` holds only the seeded AI-bridge keys — no external AI key,
Pinggy token, presenter key, or active token line. A Pro token later pasted into Settings is written
to `data/.env` by the console itself (§11); never ask for it in chat, put it in `settings.json`, or
echo it. Keep `.env` at `0600` or the `env_readable` warning fires (check §9).

## 4. Copy the reference code and adapt paths

Copy from `simple-ars/docs/muse-space/reference/` into `~/workspace/ars-muse-space/`: `shim.py`,
`muse_ai_bridge.py`, `start_console.sh`, `repair.sh`, `units/`, `host.js`, `actions.ts`,
`index.html`, `hooks/` (scripts + `prompts.md`), `README.md`. What each piece does:
[reference/README.md](reference/README.md), [specification.md](specification.md) — verify against
those, don't restate them.

Adapt paths only. Reference code assumes `$HOME/workspace/ars-muse-space`; if this VM differs,
rewrite that absolute path everywhere (`start_console.sh`, `repair.sh`) in one sweep. The systemd
unit files carry a `/home/<USER>` placeholder that **must always be replaced** with the real home
path, on every VM — then grep to prove no `<USER>` or stale path remains. Don't change ports, endpoints, or behaviour; if the
reference looks wrong, say so in the report instead of silently "improving" it. `chmod +x
start_console.sh repair.sh`.

## 5. systemd: shim and bridge only

One announced `sudo` batch:

```bash
sudo cp units/ars-shim.service units/ars-bridge.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now ars-shim ars-bridge
curl -fsS http://127.0.0.1:8100/healthz
curl -fsS http://127.0.0.1:8200/healthz
```

Shim and bridge are loopback Python with no outbound needs, so systemd is safe and gives
restart-on-crash. Keep unit copies in `units/`: systemd state is wiped on VM replacement and
`repair.sh` reinstalls from them. There is deliberately **no console unit** (§6).

## 6. The console: agent-launched, never systemd

```bash
~/workspace/ars-muse-space/start_console.sh
curl -fsS http://127.0.0.1:8300/api/healthz
```

Hard rule, learned the expensive way: the console starts the engine and tunnel, which must inherit
the egress proxy from the agent environment. A systemd process cannot use the proxy credentials, so
a systemd console looks healthy locally, then every class start silently fails to reach the tunnel.
**Never create a systemd unit for the console**; disable and remove any from an earlier attempt.

Keep all three launch details in `start_console.sh` when adapting paths:

- **Clean `NO_PROXY`:** `NO_PROXY=127.0.0.1,localhost` (plus lowercase `no_proxy`) — the inherited
  value can contain bracketed IPv6 entries that crash the public-link check. Loopback bypasses the
  proxy; everything else uses it.
- Absolute `--data-dir ~/workspace/ars-muse-space/data`, never relative, so seeded settings, `.env`,
  sets, and runs are found regardless of cwd.
- `--port 8300 --no-browser --agent-mode`, detached via `setsid nohup` into `console.log`, poll
  `/api/healthz`, fail loudly with the log tail.

**Never tunnel the console, shim, or bridge.** The only public surface is the engine (8000), exposed
by the console's own tunnel for audience/presenter pages. Ports 8100/8200/8300 stay on loopback — no
tunnel, port-forward, or public URL, at build time or later.

## 7. Hooks: four, prompts from the reference

Create four hooks using the prompts, intervals, and delivery in `hooks/prompts.md` (§4), semantics
exact:

| Hook | Poll | Job |
|---|---|---|
| `ars-health` | 60 s | Check three `healthz`; on failure run `repair.sh` agent-side (never systemd console); stay silent after a successful repair; message main chat only if still down after repair. |
| `ars-wake` | 5 s | If `wake.json` exists (shim found console down at space open), run `repair.sh`, confirm health, silent on success. |
| `ars-ai-bridge` | 5 s | Answer each `ai-bridge/pending/*.json`; write **only reply text** (exact JSON if asked — no fences/commentary) to `ai-bridge/done/<same-id>.txt`, in the request's language. |
| `ars-send-files` | 5 s | Deliver every `notify.d/*.json` oldest first: `export`/`results` as main-chat attachments, `permission` verbatim; delete after delivering; report missing files, never drop silently. |

The 60 s health hook covers what wake cannot see (shim itself down after VM replacement, when
`wake.json` cannot be written). Hook creation is an early approval batch (§0).

## 8. Build the space: bundle byte-identical + host.js + actions

Create the TypeScript space (title in the teacher's language, e.g. "ARS Live Voting" / 「ARS 即時投票」):

- **Bundle byte-identical.** Copy the console's whole `static/`
  (`simple-ars/console/src/simple_ars_console/static/`) into space `client/` — whatever the
  installed console contains. Never edit, minify, or "fix" bundle files; fixes belong upstream.
  Prove with `diff -r` against `static/` (excluding shell adaptations below); keep the clean result
  for the report.
- **`client/host.js`** from the reference, loaded **before** `console.js`: defines
  `window.SIMPLE_ARS_CONSOLE_HOST` (contract: [specification.md](specification.md), "Host object"),
  serves the bundle's relative `i18n/*.json`/`version.json` fetches from bundled copies, shows the
  permission hint at class start / on `connection_blocked` (throttled, non-blocking, teacher's
  language only). Copy as-is.
- **`client/index.html`** from the reference: `lang`/title in the teacher's language, empty inline
  favicon (`<link rel="icon" href="data:,">`), relative stylesheets, `host.js` above `console.js`,
  mobile footer-clearance style — the only permitted differences from the bundle shell. Generate
  stylesheet tags from the bundle's `index.html`, never by hand, and prove they match: `diff <(grep
  -o 'href="[^"]*\.css"' client/index.html) <(grep -o 'href="[^"]*\.css"'
  simple-ars/console/src/simple_ars_console/static/index.html)` must be empty.
- **`server/src/actions.ts`** from the reference: exactly `hosted` and `savefile`, forwarding to the
  shim verbatim ([specification.md](specification.md), "Space actions"). No console logic or payload
  rewriting.

Build/audit via normal space tooling. A space reimplementing console screens instead of hosting the
bundle is a failed build, however good it looks.

## 9. Verification: local only — no connection tests

Verify on the real surfaces, **locally only**. At the point of action, again: no class, no tunnel,
no gate/public-link check, no probing Pinggy/Cloudflare/public URLs (§0). Record each leg **passed**
/ **failed** / **unverified** with the reason.

- [ ] **healthz ×3**: `8300/api/healthz` (with `core_ok: true`), `8100/healthz`, `8200/healthz`
  answer.
- [ ] **`api_version`** in `GET /api/state` (shim `/state`, or direct with `X-Console: 1`) is `1`
  ([README.md](README.md) "tested with" table). Else stop — wrong contract; don't paper over it.
  Newer core/console than the table are fine.
- [ ] **`version.json` match**: bundle `version.json` equals installed console (`versions` in state,
  `api_version` both sides = 1; core/console at or newer than README "tested with" table). Mismatch = bundle not copied from
  installed console: recopy, rebuild.
- [ ] **Seed preserved**: agent mode on, AI = bridge, tunnel `pinggy`, allowed tunnels as seeded, no
  `env_readable`, `pinggy_token_set: false`.
- [ ] **Hosted Settings hiding**: no sets folder, presenter port, update switch, "My own
  address"/"Same Wi-Fi only"; tunnel menu = allowed only; AI read-only as provided by the app;
  named-tunnel/About point to asking the agent in chat; teacher's one language
  ([hosted-console.md](hosted-console.md)).
- [ ] **AI, local bridge only**: `state.ai.state` `checking` → `done`, bridge picked — talks only to
  `127.0.0.1:8200` + worker hook. Stuck `checking`: §12. Optional: one Write-with-AI proposal
  propose → ready → discard, labelled separately.
- [ ] **Sets/samples**: zero sets; welcome offers samples card. Don't add samples to test — that's
  the teacher's first tap.
- [ ] **`saveFile` local file**: arrives in the **main chat**, toast in the teacher's language. No
  class report/zip.
- [ ] **Space audit**: desktop + phone-width clean (no console errors/overflow, Settings hiding,
  footer versions match). Emulation ≠ real phone: label real-phone rendering unverified.

### Deferred to the first real class (unverified)

Not build steps — don't run them even if the teacher is present. List each **unverified** at
handover, with the free-Pinggy silent-card warning (§10): class start/gate + public audience URL;
permission hint appearing/clearing; real public vote from outside the VM; mobile presenter copy-link
interstitial on a real phone (+ landscape presenter in Safari/Chrome); stop → report/zip via
`saveFile`. A later joint class test is separate and explicitly requested: warn about the card
first, then run it.

## 10. Clean handover, and permission cards in daily use

- **Zero question sets.** Remove your test sets/runs/exports (build artefacts only — on a rebuild,
  never delete teacher data without explicit confirmation). Confirm `state.sets` empty, no class
  running, tunnel `pinggy`, no token seeded.
- **Samples offered, not seeded**: the welcome offers them; the teacher adds them in one tap. Don't
  pre-add "to be helpful".
- Tell the teacher in their language, in the main chat: where the space is, first step (add samples
  or create a set), how a class starts, files arrive in the main chat, and the card facts below.
  State plainly: build ran **no connection test**, so the first real class is the live test,
  **unverified** until then. Keep it short.

**Permission cards in daily use — say this plainly:**

- Free Pinggy picks a **random high port each session**; the class-start link check raises a Muse
  network card that on mobile can wait **silently** in the main chat while the console sits on
  tunnel testing. Mitigations: in-space hint + main-chat `permission` notice. Fix: check main
  chat/permissions, **approve the widest scope**, start continues by itself.
- Widest scope helps but **cannot eliminate** the card on free Pinggy (next port differs; no
  any-port wildcard). Never promise otherwise. Pro/named tunnels (port 443, stable address) raise no
  per-session card once approved — that, not speed, is the reason to adopt one (§11).
- Free sessions end after 60 minutes; console reconnects with a new address — teacher republishes
  QR/link; nothing is broken.

**Self-heal:** after an idle week or VM replacement, units/processes are gone but
`~/workspace/ars-muse-space/` and the hooks persist; health (≤60 s) or wake runs `repair.sh`
(reinstall units, relaunch console agent-side) while the page says it may be restarting and
reconnects itself. Teacher version: "If it says reconnecting, wait a minute and reopen; still down
after a few minutes, ask me in the main chat." A class running when the VM died has ended; votes are
kept, Results can still report.

## 11. Optional later extras (not at build time)

Only when the teacher asks or hits free-tier limits; each its own job/approval batch. §6 stands:
tunnel exposes the engine only — **never tunnel console, shim, or bridge**.

**Pinggy Pro** (stable address, no per-session card): teacher pastes the token **only into the
Settings field** (Settings → How the audience joins → Pinggy Pro; whole dashboard command OK,
console keeps only the token), stored by the console in `data/.env` (0600), never returned (state:
`pinggy_token_set` only). **Never ask for it in chat**, write it to `settings.json`, or echo it.
Select Pro in Settings; no test class — next real class is the check, unless the teacher explicitly
asks for a live test.

**Cloudflare named tunnel** (teacher's domain): files via chat as secure uploads — config `.yml` +
credentials `.json`. **Never accept/request `cert.pem`** (account-level; can create/delete tunnels).
Install under `~/.cloudflared/` `0600`; install `cloudflared` agent-side (`PATH` or `data/bin/`;
`allow_cloudflared_download` stays `false`); set `tunnel_config` absolute path in `settings.json`
while console stopped; relaunch via `start_console.sh`; select named tunnel in Settings. First
`ingress` rule: public `hostname`, `service: http://127.0.0.1:8000`. **Https for everything public**
(`https://<hostname>` audience/presenter); only the local ingress hop is `http` — never `https` in
`service`, never hand out an `http://` public link. **Bot Fight Mode off** for the hostname/zone
(Security → Bots) or POSTs are challenged and start fails (`gate_failed_no_post`). Recommend a
**Muse-only tunnel/hostname** so Bot-Fight-off, approvals, and changes stay classroom-scoped.

## 12. Troubleshooting

`tunnel_status.code`, `class.gate`, and `console.log` name almost every failure (codes:
[specification.md](specification.md), "Tunnel status codes"). State messages are in the teacher's
language; show them.

| Symptom / code | What to do |
|---|---|
| `console_unreachable` (502, reconnecting) | Console down; `wake.json` written. Wait ≤60 s for hook `repair.sh` or run it agent-side; recurring → `console.log` tail. Never a systemd console unit. |
| `gate_failed_no_post` | GET works, POSTs don't return. Free Pinggy: silent card? approve widest, retry. Named: Bot Fight Mode off (§11). Else another tunnel. |
| `gate_failed_none` | Public address silent at link check. Waiting card? tunnel address? retry (start retries itself). Persistent: Pro/named, or VM egress. |
| `connection_blocked` | ssh can't reach Pinggy:443 — a waiting card looks identical. Approve widest scope; verify agent-launched console inherited proxy (§6). |
| `token_missing` / `token_invalid` | Teacher (re-)pastes token into Settings (§11) — never chat, never retry a rejected value, never ask to see it. Or back to Free. |
| `ai_checking` (409) | Wait, retry. Stuck: bridge up (`8200/healthz`)? `ars-ai-bridge` hook answering `pending/`? |
| `api_version` mismatch | Bundle ≠ installed console: stop classes, recopy `static/`, check `version.json` vs state, rebuild. Console `api_version` ≠ 1 or `core_ok` not true → stop, report. Newer than table is fine. |
| `env_readable` | `chmod 600 data/.env`. |
| `no_samples` / proposal `error` | Non-editable/PyPI install: reinstall editable from clone (§2), restart console. |

## 13. Handover report

Short, in the teacher's language: versions installed (§2), space name, UI language; checklist leg
by leg (passed/failed/**unverified** + reasons); cards raised + free-Pinggy first-class warning;
clean-handover confirmation (zero sets, samples offered, Pinggy Free, no token); Pro/named extras,
one line each — offered, not pushed.
