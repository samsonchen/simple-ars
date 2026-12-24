# Build prompt — ARS space (English UI)

Copy the text box below — use the copy button at its top-right — and paste it into your Muse main
chat. It asks Muse to build your ARS live-voting space: the Simple-ARS console, hosted inside Muse,
ready for your first class.

```text
Please build my ARS live-voting space in Muse, from scratch, following the Simple-ARS Muse build
procedure exactly.

1. Clone `https://github.com/samsonchen/simple-ars` into `~/workspace/ars-muse-space/simple-ars`.
2. Read `docs/muse-space/build-procedure.md` in that clone and follow it step by step — it is the
   only home for the build steps. Also read "The console for agents" and "Hosted mode" in
   `docs/for-ai-agents.md` (the console-behaviour contract). Copy reference code, seeds, and hook
   prompts from `docs/muse-space/reference/`; don't write your own versions.

My choices:

- **UI language: English.** Seed `ui_language: "en"`, space name "ARS Live Voting", every host-side
  message (toasts, overlays, hints, reports to me) English only — never bilingual.
- **Tunnel: Pinggy Free to start.** No account, no token. I know a permission card can appear at
  class start on the free tunnel and may wait silently on mobile; warn me at handover that my first
  real class is the live test, and never promise the cards are gone. Pro/named tunnel only if I
  later ask.
- **AI: Muse itself** via the local bridge. No external AI, no API key from me. Never ask me to
  paste a password, token, or key into chat; a Pro token, if ever, goes only into the console
  Settings field, which stores it in `.env`.

Non-negotiables, even if you skim the procedure:

- **Editable install from the clone** (`pip install -e ./simple-ars -e ./simple-ars/console`), never
  PyPI — samples and AI rules depend on it. Latest release; the README table is "tested with"
  (newer is fine) — stop only if `core_ok` is not true or `api_version` is not 1, and report
  what you installed.
- Seed `settings.json`/`.env` **before first console start** by copying
  `reference/settings.example.json` and `reference/env.example` (then set only `ui_language`);
  `.env` 0600, AI-bridge keys only — no external key, no Pinggy token.
- **Console agent-launched via `start_console.sh`, never systemd** (must inherit the egress proxy;
  clean `NO_PROXY=127.0.0.1,localhost`, absolute `--data-dir`). systemd only for shim and AI bridge.
  **Never tunnel the console, shim, or bridge** — only the engine, via the console's own tunnel.
- Four hooks from `reference/hooks/prompts.md` (health, wake, AI bridge, send-files) for self-heal
  after idle/VM replacement and file delivery to this chat.
- Space shows the **console's own page, bundle byte-identical**, plus reference `host.js` and the
  two actions. No reimplemented screens, no patched bundle files.
- **No connection tests during the build** — aim for zero permission cards. No class, tunnel,
  gate/public-link check, or probing Pinggy/Cloudflare/public URLs; no external AI test (local
  bridge only). Unavoidable install/system cards: announce each first, tell me to approve the widest
  scope.
- **Verify local only** per the procedure checklist (localhost healthz, `api_version`/`version.json`
  match, hosted Settings hiding, seed/sets/samples, local AI check, `saveFile` local file to this
  chat, space audit). First real class = live test: class start/gate, public vote, presenter
  interstitial, permission hint, stop → report/zip are **unverified** until then — name them at
  handover with the free-Pinggy card warning. Label every leg passed / failed / **unverified**.
- **Clean handover**: zero sets (remove your test sets/runs/exports; don't seed samples — the
  welcome offers them, I'll add them), Pinggy Free, no class running, no token seeded.

Use procedure defaults, tell me what you chose, ask only when a real decision is mine. Finish with
the procedure's handover report: versions, checklist with unverified legs named, cards raised (aim:
zero), clean-handover confirmation.
```
