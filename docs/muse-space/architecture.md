# Architecture

The console is the system. Everything Muse adds — the space, the shim, the AI bridge, the hooks — exists to put the
console's own page in front of the teacher, feed it an AI, publish the class to the audience's phones, and keep the
processes alive in a VM that can be replaced under them. No question-set, tunnel, voting or report logic is
reimplemented on the Muse side. Exact contracts are in [specification.md](specification.md); build steps in
[build-procedure.md](build-procedure.md); the host contract and hidden settings in
[hosted-console.md](hosted-console.md).

## Diagram

```mermaid
flowchart TB
    space["Muse space (teacher)<br/>hosted bundle + host.js"]
    mainchat["Muse main chat<br/>files + notices"]
    subgraph vm["Muse VM — all services on 127.0.0.1"]
        shim["Shim :8100 (systemd)"]
        console["Console :8300<br/>agent mode, agent-launched (never systemd)"]
        engine["Engine :8000 (one class, started by console)"]
        bridge["AI bridge :8200 (systemd)<br/>queue: pending/ → done/"]
        data[("data/ settings, sets, runs<br/>.env (0600, secrets)")]
        hooks["Hooks: ars-health 60 s, ars-wake / ars-ai-bridge / ars-send-files 5 s"]
        repair["repair.sh"]
        worker["Muse worker (Muse's own AI, no external key)"]
    end
    tunnel["Tunnel: free Pinggy TCP (default)<br/>Pinggy Pro / named (optional)"]
    phones["Audience phones + presenter page"]
    space -->|"space actions"| shim -->|"hosted requests"| console
    console -->|"starts per class"| engine -->|"only engine tunneled"| tunnel --> phones
    console -->|"AI calls"| bridge -->|"queued prompt"| hooks -->|"wakes"| worker
    worker -->|"answer via queue"| bridge
    space -->|"file delivery"| shim -->|"exports/ + notify.d/"| hooks -->|"file / notice"| mainchat
    console <--> data
    shim -.->|"console unreachable: wake.json"| hooks -->|"services down"| repair
    repair -.->|"restarts shim/bridge, agent-launches console"| console
```

## Components and why

**Space (hosted bundle + `host.js`).** Shows the console's own page so the teacher's screens stay identical to
upstream; `host.js` is the only Muse-side page code and carries the host contract, the mobile mitigations and the
file-delivery toast ([hosted-console.md](hosted-console.md)). The bundle is copied from the same install as the
running console and the build verifies the match
([build-procedure.md](build-procedure.md#8-build-the-space-bundle-byte-identical--hostjs--actions)); never edit the
bundle — recopy and rebuild.

**Shim (:8100, systemd `ars-shim`).** The teacher's browser cannot reach the VM's localhost and space actions speak
JSON only, so the page cannot be iframed or proxied directly. The shim is the narrow door: it validates and forwards
console API calls (pictures, exports and report/zip files travel as base64 inside JSON), receives delivered files into
`exports/` for main-chat delivery — never a blob download, which the space webview blocks — and holds no state beyond
the `notify.d/` queue, `wake.json` and `exports/`. When the console is unreachable it answers offline and writes
`wake.json` (throttled) so repair starts within seconds; on free-Pinggy starts and `connection_blocked` it posts the
permission-card notice to the main chat. Endpoints: [specification.md](specification.md#shim-endpoints-1270018100).

**AI bridge (:8200, systemd `ars-bridge`).** A minimal OpenAI-compatible endpoint the console is seeded to call, so
grouping, name checks, the report summary and Write with AI are answered by Muse itself — no external account, key or
bill; the seeded key is a placeholder the loopback-only bridge does not check. Each prompt is queued as a file for a
Muse worker woken by hook; the bridge waits up to 280 s, then fails with a timeout rather than falling back to another
provider, and clears leftovers on start so no worker answers a dead request. Seeded values and endpoints:
[specification.md](specification.md#ai-bridge-endpoints-1270018200).

**Console (:8300, agent-launched, never systemd).** Owns sets, settings, class start/stop, tunnels and reports. It
must run in the agent environment because VM egress goes through a proxy whose credentials are bound to the agent's
identity, which a systemd process cannot use; the engine and tunnel inherit the console's environment, so a systemd
console looks healthy locally and then every class start silently fails to get out. The shim and bridge make no
outbound calls, so they are safe as systemd units. Two details in `start_console.sh` are load-bearing: a clean
`NO_PROXY=127.0.0.1,localhost` (the inherited value can contain bracketed IPv6 entries that crash httpx during the
public-link check) and an absolute `--data-dir` under the workspace, so repair always finds the same settings, `.env`,
sets and runs. Agent mode means no update check or downloads at start and only the seeded AI is tested; the seed
offers only tunnels that can work here. Launch procedure:
[build-procedure.md](build-procedure.md#6-the-console-agent-launched-never-systemd); seed:
[specification.md](specification.md#seeds).

## Engine and the tunnel: the only way in

Starting a class starts the engine (:8000) and publishes **only the engine** through the chosen tunnel; shim, bridge
and console are never tunneled or publicly bound, so the audience reaches the voting pages and nothing else. The
presenter page is the engine's `/present` route at the public address, with the presenter key.

- **Free Pinggy (default)** runs through the system `ssh` on port 443 — no account or token, so a first class needs
  zero setup. It runs as a raw **TCP** tunnel, not HTTP: Pinggy's free HTTP tunnels put a browser screening page in
  front of every audience phone, while TCP gives a plain `http://<host>:<port>` address with none. The costs:
  60-minute sessions, a new address and random port per session (a QR code already on a slide goes stale on
  reconnect), **unencrypted http** — acceptable for a class vote, and worth telling the teacher — and the permission
  card below.
- **Pinggy Pro (optional extra)** is an HTTP tunnel with an https address, no screening page and a persistent address;
  the token lives only in `data/.env` (mode `0600`), never in settings or any API answer. Setup:
  [build-procedure.md](build-procedure.md#11-optional-later-extras-not-at-build-time).
- **Cloudflare named tunnel (optional extra)** is agent-set-up only: the agent installs the tunnel files and
  configuration; the page tells the teacher to ask in chat. "My own address" and "Same Wi-Fi only" cannot work —
  phones cannot reach the VM — and are not offered ([hosted-console.md](hosted-console.md#what-hosted-mode-hides)).

### The permission card on free Pinggy

Muse's egress rules approve outbound destinations; free Pinggy's random high port means the console's public-link
check raises a network-permission card, which on mobile can wait silently in the main chat while the console sits on
"testing the connection". Three host-side mitigations: `host.js` shows a non-blocking, single-language hint on class
start and on `connection_blocked` (throttled to once per 5 minutes), dismissing after 12 s — before the console's own
15 s slow-start hint, and suppressed while that hint (`#class-slow`) is on screen, so one wait never shows two hints;
the shim posts the same warning to the **main chat** in the teacher's `ui_language`, visible even if the teacher is
not looking at the space; and the console's upstream slow-start hint asks the teacher to allow network access if
something is asking. Approving the widest scope offered lets the start continue by itself. Durable grants cover the
fixed Pro/named destinations; the random free port cannot be pre-approved — a platform limit, not a bug. Hence the
build runs **no connection test** (no test class, tunnel start or public-URL probe), verification is localhost-only,
and the first real class is the live test, unverified at handover
([build-procedure.md](build-procedure.md#0-permission-cards-aim-for-zero--no-connection-tests-during-the-build)).

### Mobile presenter link

The presenter page needs landscape, and Muse's embedded browser cannot rotate, so on a phone the presenter link shows
a copy-the-link interstitial (paste into Safari or Chrome, rotate) with copy and back-to-console only — **no "open
anyway"**, because the embedded browser is the broken path. **Run the class from my phone** points at a QR page meant
for another phone to scan, so the interstitial rewrites it to the presenter page itself before offering it for
copying. Desktop and non-presenter links open directly. All host messages are in one language, the teacher's
`ui_language`, never bilingual ([specification.md](specification.md#language-rules)).

## Hooks and self-heal

| Hook | Poll | Job |
|---|---|---|
| `ars-health` | 60 s | Backstop: services down → run repair. |
| `ars-wake` | 5 s | Watches `wake.json` (shim writes it when the console is unreachable) so repair starts in seconds. |
| `ars-ai-bridge` | 5 s | Watches the AI queue; wakes a Muse worker per queued prompt. |
| `ars-send-files` | 5 s | Delivers queued exports, reports/results and permission notices to the main chat, oldest first. |

### Self-heal after VM replacement or idle time

A replaced VM loses the systemd units and every process; an idle week can do the same. Workspace files survive, so
repair is reconstruction, not reinstall: `repair.sh`, run in the agent environment, copies the shim/bridge units back
into systemd and enables them, relaunches the console through `start_console.sh`, checks the three health endpoints
and clears `wake.json`. If the shim itself is down nothing can write `wake.json`, so the 60 s health hook is the
backstop; the whole heal takes about **1–2 minutes** from the space being opened. Meanwhile the page says the app may
be restarting it, keeps polling and recovers by itself — no reload. Data survives in the workspace (`data/`,
`exports/`, queues); a class running when the console stopped has ended, its votes kept for Results, and no heal
pretends it is still live.

## Security shape

Everything binds loopback; only the engine is tunneled, only while a class runs. The console requires a loopback
`Host` and, for state changes, a header the shim adds only after validating the path, so the space cannot reach
arbitrary local services. Secrets live only in `data/.env` (`0600`); state answers carry the presenter key and are
treated as secret. Full rules: [specification.md](specification.md#security-rules).
