# Quick-fire Questions Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `time_limit: [read, answer]` makes a quick-fire question: Next warns and starts a reading countdown, voting opens and closes by itself.

**Architecture:** New session state `reading` with an `opens_at` time, driven by the existing `check_deadline()` tick/lazy checks; payloads add `read_time`/`read_left_ms` and per-question `quick_fire`; both pages reuse the existing local-countdown logic.

**Tech Stack:** Python 3.12, FastAPI, pytest; plain ES modules.

**Spec:** `docs/superpowers/specs/2026-12-09-quick-fire-design.md` (builds on `docs/superpowers/specs/2026-12-09-vote-time-limit-design.md`).

## Global Constraints

- `time_limit: N` (5–600) unchanged. `time_limit: [R, A]`: exactly two whole numbers (not bools), R 3–60, A 5–600. `Question.time_limit` = A; new `Question.read_time` = R or None.
- List error text: `time_limit must be one number (seconds to answer, 5 to 600) or two: [seconds to read, 3 to 60, seconds to answer, 5 to 600]` (question-label prefix).
- Session state values: `idle | reading | voting | stopped`. In `reading` only `start` is allowed; everything else `409 not_allowed`.
- Next onto a quick-fire question → `reading` at once; Previous/Clear → `idle`; Start in `idle` on quick-fire → `reading`; Start in `reading` → `voting` now.
- Reading ends: `started_at = opens_at`, `deadline = opens_at + time_limit`; event `voting_started` with `by: "time"` (presenter: `by: "presenter"`). No grace before opening.
- Strings (en / zh-TW): Next label "Next: Quick-fire ▶" / "下一題：快問快答 ▶"; eyebrow "Quick-fire" / "快問快答"; projector reading label "Voting starts in" / "開始作答倒數"; phone reading "Voting starts in {t} s" / "{t} 秒後開始作答"; idle quick-fire line (both pages) "Quick-fire: {r} s to read, {a} s to answer" / "快問快答：閱讀 {r} 秒，作答 {a} 秒". Remove `time_limit_rule`; idle plain-timed projector line = `time_limit_short`.
- Clients never compare `Date.now()` with server times; countdowns use performance.now() minus rtt/2, as today.
- Samples use both forms (Samson): quiz samples 2 questions `[5, 20]`, others `20`; party samples one `[5, 20]`, one `20`.
- Commit subjects in plain words; end messages with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Never push. English/Traditional Chinese only; shared docs and English samples English only.

## Review Focus

1. Double tap on Next onto a quick-fire question → the second tap is `stale` or `not_allowed`, never skips it (Task 1 test).
2. `reading` must not trigger AI grouping, results or accept votes (Task 1 test on `vote()` and `Grouper.wanted()`).
3. Resume during reading, and resume after both reading and answering passed (Task 1 tests).
4. Bilingual file: the Next label and the idle quick-fire line fit (Task 2 browser check).
5. `time_limit: [5]`, `[5, 20, 30]`, `[2, 20]`, `[5, true]`, `[]` → the list error (Task 1 test).

---

### Task 1: Parse and run quick-fire on the server

**Files:** `src/simple_ars/questions.py`, `src/simple_ars/state.py`, `src/simple_ars/app.py`, `src/simple_ars/grouping.py` (and any other `state == "idle"` use that must include `reading`), `.claude/skills/make-ars-questions/rules.md` (document both forms), tests in `tests/test_questions.py`, `tests/test_state.py`, `tests/test_api.py`, `tests/test_resume.py`, `tests/conftest.py`.

**Interfaces — Produces:**
- `Question.read_time: int | None`; `Question.quick_fire` property.
- `Session.opens_at: str | None` saved/loaded; state `reading`.
- `Engine.read_left_ms() -> int | None` (ms while reading, else None); `check_deadline()` also opens voting when `clock() >= opens_at`.
- Presenter payload: `questions[i].quick_fire`; current question `read_time`, `read_left_ms`. Phone state: `status` may be `reading`, `read_left_ms` while reading, `question.read_time`.

- [ ] Tests first (names indicative): `test_time_limit_pair_parsed` (`[10, 20]` → read 10, limit 20; bad lists from Review Focus 5 → list error; single number unchanged); `test_next_onto_quick_fire_starts_reading` (state `reading`, `read_left_ms == 10000`, event `reading_started`); `test_reading_blocks_navigation_and_votes` (next/prev/stop/clear → not_allowed; vote → not_open); `test_reading_ends_opens_voting_anchored` (advance 10.3 s → voting, `started_at == opens_at`, `time_left_ms == 19700`, event by `time`); `test_start_during_reading_opens_now` (by `presenter`, deadline from now); `test_prev_and_clear_land_idle_then_start_reads`; `test_grouper_ignores_reading`; resume tests (during reading keeps opens_at; after both passed → voting then stopped after the checks); API payload test (quick_fire flags, read fields, phone `reading` status).
- [ ] Implement; `uv run pytest -q` all pass.
- [ ] Commit: `Quick-fire questions: time_limit: [read, answer] gives reading time, then voting opens and closes by itself`.

### Task 2: Presenter and phone screens

**Files:** `src/simple_ars/i18n.py`, `src/simple_ars/static/present.js`, `src/simple_ars/static/app.css`, `src/simple_ars/static/audience.js` (+css if needed), tests `tests/test_api.py` (strings).

- [ ] Strings from Global Constraints; remove `time_limit_rule` and use `time_limit_short` for the idle plain-timed line.
- [ ] Presenter: Next label from `S.questions[current_index + 1].quick_fire` on question screens, scoreboard screens and the title page (title page: `S.questions[0]`). Reading view per spec (eyebrow, preview options, "Voting starts in" + number + shrinking bar in accent, footer [Start Vote] only). Idle quick-fire line. Layout key must include the session state so reading → voting rebuilds.
- [ ] Phone: idle quick-fire line; reading view (options disabled, "Voting starts in N s" countdown from `read_left_ms`, local performance.now countdown); voting as now.
- [ ] Browser check (scratchpad script, `--no-tunnel --port 8765 --new-session`, a temp file with Q1 plain choice, Q2 `time_limit: [5, 8]`, `language: bilingual` for one run and `en` for one): screenshot Q1 stopped with the Next label, Q2 reading (presenter + phone), Q2 voting, Q2 stopped by itself. Kill server; delete the `runs/<ts>` it made.
- [ ] `uv run pytest -q`, `node --check` both JS files. Commit: `Quick-fire questions: the Next button warns the room, and the projector and phones count down the reading time`.

### Task 3: Samples, skill and docs

**Files:** six `questions/sample*.yaml` (headers + quiz/party usage per Global Constraints), `.claude/skills/make-ars-questions/SKILL.md` (reminder mentions quick-fire `[read, answer]`), `docs/user-manual.md`, `README.md`, `site/index.html`, `site/zh-tw/index.html`, `docs/design-plan.md`, `docs/decisions.md` (Q39 after Q38), `CHANGELOG.md` (Unreleased), `CLAUDE.md` (status sentence; also drop the obsolete "Voting stops by itself at 0" wording anywhere in docs).

- [ ] Edit; `for f in questions/sample*.yaml; do uv run simple-ars --check $f; done` → six OK; `uv run pytest -q`.
- [ ] Commit: `Quick-fire questions: samples, the skill and the docs explain time_limit: [read, answer]`.
