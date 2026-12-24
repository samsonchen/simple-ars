# ARS in Muse — the simple-ars console as a Muse space

Documentation for running [simple-ars](https://github.com/samsonchen/simple-ars) inside Muse: the teacher opens a Muse
space (**ARS 即時投票**) and gets the simple-ars console's own page, while the console runs in the Muse VM. It is built on
simple-ars **hosted mode** (simple-ars issue #6): the console page is copied into the space unchanged, and a small
host layer carries its API calls to the console process.

Tested with (the only versions table in this set; newer releases are fine — stop only if `core_ok` is not `true` or `api_version` is not `1`):

| Part | Version |
|---|---|
| simple-ars core | 2.3.0 |
| simple-ars console | 1.9.5 |
| `api_version` | 1 |

## What the teacher gets

- **The real console, not a reimplementation.** Question sets, the set editor, Write with AI, Class, Results and
  Settings are the console's own screens and wording, in English or Traditional Chinese (Taiwan usage) as selected in
  Settings — except the host-owned items in [hosted-console.md](hosted-console.md#what-hosted-mode-hides): folders,
  ports and AI setup belong to Muse, not to the teacher.
- **A class the audience joins from their phones.** Starting a class runs the engine in the VM and publishes it
  through a tunnel — by default Pinggy Free: no account, no token, nothing to install. The console shows the audience
  link and QR code; the audience （聽眾） votes from it, and the presenter （講者） drives the questions from the console or
  the presenter page on a phone. Tunnel trade-offs:
  [architecture.md](architecture.md#engine-and-the-tunnel-the-only-way-in).
- **AI with no key to buy or paste.** Grouping answers, the report summary and Write with AI proposals are answered by
  Muse's own AI through a local bridge. The teacher never sees an API key, model name or provider choice; Settings
  shows the AI as provided by the app.
- **Files in the main chat.** Exports, the class report and the results zip are delivered to the Muse main chat
  instead of downloading in the browser, because blob downloads do not work in the space webview; the page confirms
  with a toast in the teacher's selected language.
- **Self-repair.** If the VM is replaced or sits idle for a week, the services come back on their own within about 1–2
  minutes of the space being opened; the teacher does not reinstall or restart anything. See
  [architecture.md](architecture.md#self-heal-after-vm-replacement-or-idle-time).

## Quick summary

The console is the system; everything Muse adds only moves JSON and files. The space shows the console's own page and
forwards its calls through a shim to the console in the VM; the console starts the engine for each class and publishes
only the engine through the tunnel to audience/presenter phones; its AI calls go to a local bridge that queues them
for a Muse worker; delivered files go from the space through the shim to the main chat. All VM services bind
`127.0.0.1` only. Diagram, components and why each constraint exists: [architecture.md](architecture.md). Exact
contracts: [specification.md](specification.md). How to build it: [build-procedure.md](build-procedure.md).

## Document map

- [README.md](README.md) — this overview: versions, what the teacher gets, limits.
- [architecture.md](architecture.md) — the diagram, each component and why: the agent-launched console, tunnel choice,
  permission card, mobile presenter link, hooks and self-heal.
- [hosted-console.md](hosted-console.md) — the host contract and what hosted mode hides or changes compared with the
  original console page, plus phone behaviour.
- [specification.md](specification.md) — exact contracts: host object, space actions, shim/bridge endpoints, console
  API subset, seeded `settings.json`/`.env`, tunnel codes, security and language rules, file formats. Rebuildable from
  it alone.
- [build-procedure.md](build-procedure.md) — the build steps and local-only verification checklist.
- [prompts/](prompts/) — ready-to-paste build prompts: [build-en.md](prompts/build-en.md) (English UI),
  [build-zh-TW.md](prompts/build-zh-TW.md) （中文介面）.
- [reference/](reference/) — reference code to copy as-is (shim, bridge, host.js, actions, hooks, units, seeds);
  file list: [reference/README.md](reference/README.md).

Upstream reference: `docs/for-ai-agents.md` in the simple-ars repository ("The console for agents" and "Hosted mode")
is the contract this setup is built against.

## Limits

- **Host-owned settings are hidden** — see the full list in
  [hosted-console.md](hosted-console.md#what-hosted-mode-hides).
- **The default free tunnel is time-boxed and can raise a permission card** on the first class start; the build
  deliberately runs no connection test, so the teacher's first real class is the live test, named unverified at
  handover. Why, and the mitigations: [architecture.md](architecture.md#the-permission-card-on-free-pinggy); build
  rule: [build-procedure.md](build-procedure.md#0-permission-cards-aim-for-zero--no-connection-tests-during-the-build).
- **Files through the space are size-capped** in either direction; a larger file is refused with the limit named,
  never truncated. Cap: [hosted-console.md](hosted-console.md#host-contract).
- **The presenter page needs a real browser on a phone** (landscape); on mobile the presenter link offers
  copy-the-link instead of opening in Muse's embedded browser. See
  [architecture.md](architecture.md#mobile-presenter-link).
- **A class does not survive the console stopping.** If the VM is replaced mid-class the class ends; votes already
  cast are kept on disk and Results can still make the report after the services heal.
- **AI answers take as long as the Muse worker takes**, and fail with a timeout if no worker answers — there is no
  external AI provider or key to fall back to.
- **Version mismatch is refused, not papered over**: if the copied page and the installed console disagree, the page
  will not start classes. Rule: [hosted-console.md](hosted-console.md#host-contract).
