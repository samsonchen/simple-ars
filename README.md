# simple_ars

A small self-hosted audience response system for talks and meetups of up to about 100 people:

- **Multiple-choice polls** with live bar charts.
- **Open-text word clouds.** Answers that mean the same thing, in English or Chinese, are grouped by `claude -p`. (AI grouping is not built yet; until then the cloud merges identical answers only.)

It runs on your laptop. Phones reach it through a free Cloudflare Quick Tunnel: no accounts, no app install, no cloud database.

## Requirements

- [uv](https://docs.astral.sh/uv/) (installs Python 3.12+ for you)
- `cloudflared`: `brew install cloudflared` (other platforms: https://developers.cloudflare.com/tunnel/downloads/)
- [Claude Code](https://claude.com/claude-code), logged in. Used only for grouping text answers; polls work without it.

## Quick start

```bash
uv run simple-ars questions/sample.yaml
```

It prints a presenter URL and opens it in your browser:

```
simple-ars ready
Presenter:  http://localhost:8000/present?key=Xa9…
Audience:   https://lamp-ocean-river-mint.trycloudflare.com
Results:    runs/20261204-140512/
```

Put the presenter page on the projector. It opens on a title page with a QR code and the session code. Each question also shows its own QR code; people can open the audience URL and type a 4-digit code. Scanning the title-page QR code is the same as typing the session code. After that, phones follow you: when you go to a question, every phone with the page open moves there by itself and waits for **Start Vote**.

Options:

| Option | Use |
|---|---|
| `--port 8000` | local port |
| `--no-tunnel` | same Wi-Fi only (`http://<LAN IP>:8000`), for testing at home |
| `--public-url URL` | you run your own tunnel to `http://127.0.0.1:<port>` |
| `--no-browser` | don't open the presenter page |
| `--runs-dir DIR` | where results go (default `runs/`) |

Tunnel modes and a pre-talk checklist: [docs/tunnel-setup.md](docs/tunnel-setup.md).

## Presenting

The title page has only **Next**. **Previous** on question 1 goes back to it.

Each question is in one of three states:

1. **Idle**: big QR code. Buttons: **Start Vote**, Previous, Next.
2. **Voting**: live results. Only **Stop Vote** is shown.
3. **Stopped**: final results. Buttons: **Clear Vote** (tap twice), Previous, Next.

Leaving a question and coming back, or pressing Clear Vote, starts a fresh round: everyone can vote again. Results never appear on phones.

If the Quick Tunnel restarts, its URL changes. The presenter screen and QR codes update by themselves and show "audience needs to rescan".

## Question file

```yaml
title: "My talk"        # required; shown on the title page
subtitle: "Somewhere · 2026-12-04"
code: "1810"            # optional session code on the title page, 4 digits, QUOTED
language: en            # en | zh-TW | bilingual (default) — fixed UI text
questions:
  - id: bubble          # unique, lowercase letters, digits, hyphens
    code: "1814"        # optional, 4 digits, QUOTED
    type: choice        # choice (2–8 options) or text (up to 140 characters)
    title: "Bubble, or the price of building infrastructure?"
    subtitle: "泡沫，還是建設基礎設施的成本？"
    options: ["Bubble", "Infrastructure", "Both", "Not sure"]
  - id: ai-dividend
    type: text
    title: "Who should get the AI dividend, and why?"
    hide_results: true  # only the response count shows until Stop
    cloud_language: bilingual
```

List order is presentation order. A question without `code` shows no code on screen; the QR code is the only way in. Full rules: [docs/design-plan.md §5](docs/design-plan.md#5-question-file).

## Results

Every run writes `runs/<YYYYMMDD-HHMMSS>/`:

- `events.jsonl`: every session, vote and action
- `sessions.csv`: one row per finished round (opens in Excel, Chinese included)
- `answers.csv`: every text answer
- `state.json`: current position, for crash recovery

## AI grouping cost

Text questions call `claude -p` with Haiku on your own Claude login, at most once every 5 seconds while answers arrive, plus once on Stop. A busy question uses a few dozen calls.

## Development

```bash
uv run pytest                                   # all tests
uv run pytest tests/test_state.py::test_name    # one test
```

Plans and decisions: [docs/](docs/README.md).
