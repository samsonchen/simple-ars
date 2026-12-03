# Changelog

Changes that matter to people running simple_ars. Newest first. The version is in `pyproject.toml`.

`uv run python tools/release.py [patch|minor|major]` makes each new version's section from the commit subjects since the last release. Notes written by hand under "Unreleased" go above that list.

## Unreleased

## 0.5.0 — 2026-12-03

### Commits

- Restart with the Quick Tunnel always starts a new session (it prints the --resume flag for the earlier run); the resume question is asked only with a fixed address (57e906b)

## 0.4.0 — 2026-12-03

### Commits

- Design for named mode and quiz (names, fastest guests, correct answers, scoreboard) (3b3ff30)
- New --cloudflare-tunnel-config option: simple-ars runs your Cloudflare named tunnel itself, one command with a fixed address (427eae6)
- Tunnel setup doc: separate example names for the tunnel, its config file and the address, and which name is which (8e1da89)

## 0.3.0 — 2026-12-03

### Commits

- Startup says how to stop (Ctrl-C); after a resume it says whether the audience must rescan the QR code (d8d3aa7)
- README: when to resume and when to start a new session (09cd23d)
- Resume question has a [q]uit choice; the Audience address in the terminal includes the session code, like the QR code (b208e10)

## 0.2.2 — 2026-12-03

### Commits

- Tunnel guide: cheap domains are fine to switch yearly; how a group can share one domain (543b8a9)
- New guide for sharing one domain with a group: setup and risks (f321497)
- Shared-domain guide: choose a domain name that doesn't point to your organization (ea1cbb1)
- Resume offers the last run of the same question file however old it is (no one-hour limit) (882265c)
- Startup output says "Presenter Remote" instead of "Remote" (bcbac8f)

## 0.2.1 — 2026-12-03

### Commits

- Show the version and release date at startup, and add --version (55a28ad)
- Print a Remote link to open the presenter page from another device (3042cf6)
- Tunnel guide: explain in plain steps what moving a domain to Cloudflare involves (da5adde)
- Tunnel guide: drop the paragraph about moving a domain's DNS (7be61a1)
- Tunnel guide: any domain works for a named tunnel; tips for choosing one (fefa160)

## 0.2.0 — 2026-12-03

### Added

- **Resume an interrupted run.** Run the same command again after Ctrl-C or a crash. If the same question file ran in the last hour, the terminal asks `[r]esume the previous session or is this a [n]ew session? [r/n, Enter to resume]`. Resuming keeps the question, the round and its votes, the presenter link, the session code and the results folder. `--resume RUN_DIR` continues any earlier run.
- **The phone page recovers by itself.** If sending an answer fails for a temporary reason (no signal, no response within 10 seconds, a Cloudflare error page), the answer stays on screen and is sent again automatically. After 2 failed updates in a row the page shows "Reconnecting…"; it goes away when the connection comes back. The audience never has to tap again.
- `tools/phone_recovery_check.py`: a browser check of the above.

### Fixed

- A typed text answer was lost, with no message, when Cloudflare returned an error page (for example 429) while sending.

### Docs

- New "More than 100 people?" section: 100 is the design size, not a limit in the code, and what actually limits it.
- New "If it stops by accident" section (README, website, user manual).
- The README starts with the website link.
- simple_ars has no server or domain of its own; use your own domain with `--public-url` if you want a fixed address.
- The Quick Tunnel limit is described as "200 HTTP requests waiting for a response at the same moment; more are refused, not queued".

### Commits

- Explain that rooms bigger than 100 people are fine (5377e0e)
- Docs: website link first, no personal domain, plainer tunnel limit (2b54365)
- Phone page recovers by itself from temporary failures (f3cff9b)
- Resume an interrupted run (crash recovery) (9f959ff)
- Add a changelog, a release script, and a testing and releasing guide (db6a2cd)
- Release script pushes every unpushed commit and checks nothing is left (a1d7fb2)

## 0.1.0 — 2026-12-02

First version.

- Multiple-choice polls with a live bar chart.
- Open-text questions with a word cloud. Answers that mean the same thing, in English or Chinese, are grouped by `claude -p` (Haiku) into circled terms, with themes beside the cloud and abusive answers hidden. Google's Antigravity CLI can be used instead (`--ai antigravity`). Without an AI CLI, polls work the same and text questions show a plain cloud.
- A title page with one QR code and one session code for the whole talk. Phones follow the presenter from question to question.
- Phones reach the laptop through a free Cloudflare Quick Tunnel by default, or `--public-url` / `--no-tunnel`.
- Results per run in `runs/<YYYYMMDD-HHMMSS>/`: `events.jsonl`, `sessions.csv`, `answers.csv`, `ai_calls.jsonl`.
- macOS, Windows 10/11 and Linux.
- User manual and website in English and Traditional Chinese.
