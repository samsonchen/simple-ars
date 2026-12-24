# Hosted console: what changes from the original

Hosted mode (simple-ars issue #6) lets an app that reaches the console only through its own JSON calls show **the
console's own page** instead of rebuilding its screens. This document is the home for the host contract and for every
difference between that page in the Muse space and the original console page in a browser. Normal desktop use is
unchanged upstream; everything below is the console's hosted-mode behaviour or the Muse host shell around it. Why the
pieces sit where they do: [architecture.md](architecture.md); exact contracts:
[specification.md](specification.md#host-object).

## Modifications to the console bundle: none

The bundle in the space — `console.js`, `console.css`, `css/`, `js/`, `i18n/`, `version.json` — is copied from the
console package's `static/` folder **byte-identical**; no bundle file is edited, patched or reimplemented, for any
reason. The page uses relative paths, has no inline scripts or handlers, no `eval` and no remote addresses, and works
under `default-src 'self'; img-src 'self' data:`. The only Muse-side page code is the host shell:

- **`index.html`** — title (ARS 即時投票）, `lang="zh-TW"` before the console loads, viewport with `viewport-fit=cover`, an
  empty inline favicon (stops a `/favicon.ico` fetch outside the space's routes), the bundle stylesheets by relative
  path (copied from the bundle's own `index.html` link tags, never listed by hand), one small style keeping the
  console footer clear of the Muse phone bottom bar, and the module scripts in order — `host.js`, then `console.js` —
  so the host object exists when the page runs. This shell is the only adaptation of the console's own `index.html`.
- **`host.js`** — the host object below, plus host-side behaviours that touch no bundle code: it answers the page's
  four static-JSON fetches (`i18n/en.json`, `i18n/zh-TW.json`, `i18n/engine.zh-TW.json`, `version.json`) from copies
  imported from the same bundle files, because the space serves the built page and its assets, not loose files; it
  sizes the console frame to the visible height inside the Muse shell (viewport minus shell header and bottom bar) so
  the footer and sidebar foot are never under the phone's bottom bar; and it carries the save toast, presenter
  interstitial and permission hint, all single-language by `ui_language` (behaviour:
  [architecture.md](architecture.md#the-permission-card-on-free-pinggy)).

## Host contract

`host.js` defines `window.SIMPLE_ARS_CONSOLE_HOST` before `console.js` loads; in hosted mode every API call, new-tab
link and file download goes through it, and the page makes no request of its own. Exact signatures and space actions:
[specification.md](specification.md#host-object).

| Member | This host |
|---|---|
| `request(method, path, body)` | One console API call (`GET`/`POST`, path under `/api/`), forwarded via the shim; resolves `{status, data}` verbatim, and `{status: 0, data: {}}` on any transport failure — status 0 is the offline signal (page says the app may be restarting it, keeps polling, recovers alone). Never rejects. Side effects: tracks `ui_language` for host messages; shows/dismisses the permission hint. |
| `openUrl(url)` | Opens a new tab (presenter page, presenter QR page, help). Exception: on mobile a presenter URL shows the copy-link interstitial instead, with the QR link rewritten to the presenter page itself — [architecture.md](architecture.md#mobile-presenter-link). |
| `saveFile({filename, mime, data})` | Hands a file (base64) to the teacher via the shim into the **main chat** — never a blob/anchor download, which the space webview blocks — with a single-language toast: sent, or failed/try again. |
| `pollMs` | `3000`: fastest state re-ask while something is going on; every 5 s otherwise, nothing while hidden. No WebSockets in either mode. |
| `maxFileBytes` | `20 * 1024 * 1024` (20 MB): largest file `saveFile` accepts; larger downloads are refused (`413 too_large`) with the limit named, never truncated. |
| `insets.bottom` | A **function**, `() => (window.innerWidth <= 768 ? 72 : 0)`: 72 px for Muse's phone bottom controls, 0 on desktop, re-asked on rotation/resize; the console lifts its selection bar, messages and last line above it. |
| `api_version` | `1` on both sides. If the state's `api_version` is not the bundle's, the page shows a notice and **will not start classes** (everything else keeps working); a different console version alone only shows the notice. Either way the bundle was not copied from the installed console — recopy from its `static/` and rebuild, never edit the bundle. Detail: [specification.md](specification.md#api_version-mismatch). |

## What hosted mode hides

The app owns the VM's folders, ports and AI setup, so the page hides everything that acts on the console computer or
cannot work for an audience joining through a tunnel:

- **Question sets folder** — seeded by the agent; the teacher works with sets, not paths.
- **System file dialogs, Open folder, Open logs, data folder** — no desktop to open them on; files move through
  `saveFile` to the main chat and import through the page's own upload.
- **PowerPoint section** — not offered on Linux at all, hosted or not.
- **Presenter/engine port** (fixed at 8000) — the presenter **key** stays visible and editable in Settings; only the
  port is hidden.
- **Update check — the whole "Other" section** — the teacher never thinks about versions.
- **"My own address" (`public_url`) and "Same Wi-Fi only" (`none`) tunnels** — the tunnel menu shows only the allowed
  tunnels (choice rationale: [architecture.md](architecture.md#engine-and-the-tunnel-the-only-way-in)).
- **Change links on the Class page** — the "audience joins" and AI lines have none; both are changed in Settings.

Three sections change wording instead of disappearing:

- **AI is read-only**: the AI in use, "provided by your app", and whether it works. No provider choices, no **Check
  again**, no setup help; when it doesn't work the page tells the teacher to ask the app — the AI is Muse's own, so
  there is no key for the teacher to fix.
- **My Cloudflare named tunnel** tells the teacher to ask the app's AI agent in chat to set it up (send the tunnel
  file to the agent); its configuration cannot be set through the API. Free Pinggy needs no help, and Pinggy Pro's
  token field stays in Settings.
- **About** no longer says the console runs on this computer; it tells the teacher to ask the app's AI agent for the
  console's logs. The agent fetches them (secrets removed) and hands the file over —
  [specification.md](specification.md#console-api-the-stable-subset).

## Transport differences the teacher can feel

- **Pictures come as JSON** (set editor, AI proposals): once per picture per visit, thumbnails at most 480 px, never
  in the state poll. An animated GIF shows its first frame as a thumbnail; the set keeps the animated file.
- **Downloads go to the main chat** with a toast (see `saveFile` above).
- **Only the public presenter link is listed.** **Open presenter page** and **Run the class from my phone** use the
  public address, never the console computer's localhost presenter page; both go through `openUrl`.
- **Offline means "restarting", not "window closed"** (status 0 above); a class that was running when the console
  stopped has ended, its votes kept for Results.
- **Slow class starts explain themselves**: the console's 15 s slow-start hint plus the host permission hint and
  main-chat notice, timed so one wait never shows two hints —
  [architecture.md](architecture.md#the-permission-card-on-free-pinggy).

## Phone behaviour

The console page works on a phone (360 px and up) in both modes; the space keeps its own frame around it and leaves
the page's width to the screen.

| Behaviour | Provided by |
|---|---|
| Below 640 px: tab row, stacked headers/rows, one-column Settings, nothing wider than screen; "Stop the class now?" under **Stop class**; set picker raises no keyboard over its list; elapsed time right across time zones (UTC VM vs Taiwan phone) | Console bundle |
| Selection bar, messages, last line above Muse's bottom controls (`insets.bottom`) | Host option, console layout |
| Footer/sidebar foot never under the phone bottom bar (frame sized to visible height) | Host shell CSS |
| Presenter link: copy-link interstitial, no "open anyway"; QR link rewritten to the presenter page | Host (`openUrl`) |
| Permission-card hint and main-chat notice on free-Pinggy starts | Host + shim |
