# Vote Time Limit Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An optional per-question `time_limit` (seconds) makes the server stop the vote by itself, with a countdown on the presenter screen and on phones.

**Architecture:** The server stores a wall-clock `deadline` on the session at Start and stops the vote (same code path as [Stop Vote]) 1.0 s after it, from a 0.25 s background tick and lazily on every vote/state request. Payloads carry `time_left_ms`; clients count down locally from it, corrected by half the poll's round trip.

**Tech Stack:** Python 3.12, FastAPI, pytest; plain ES modules (no build step).

**Spec:** `docs/superpowers/specs/2026-12-09-vote-time-limit-design.md`

## Global Constraints

- Key name `time_limit`; integer seconds **5 to 600**; YAML booleans and non-integers are errors; allowed on `choice` and `text`, error on `scoreboard`.
- Error texts: `time_limit must be a whole number of seconds from 5 to 600`; `time_limit is not allowed on a scoreboard` (prefixed with the question label like other question errors).
- `GRACE_SECONDS = 1.0`; background tick every 0.25 s, under the engine `asyncio.Lock`, cancelled on Ctrl-C with the other side tasks.
- `voting_stopped` event gets `by: "presenter"` or `by: "time"`.
- A phone's clock never decides anything; clients never compare `Date.now()` with server times. Use `performance.now()`.
- Display: whole seconds rounded up, never below 0; under 60 s `12`, from 60 s `m:ss`.
- Phone line: "12 s left" / "還剩 12 秒"; from 60 s "1:30 left" / "還剩 1:30". English or Traditional Chinese only.
- Presenter countdown turns the warning color (`--amber-text` family) for the last 5 seconds.
- Polling intervals and ETag scheme unchanged. Audience page stays < 50 KB, no sound, no animation.
- Commit subjects in plain words for people running simple_ars; end commit messages with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Never push.
- Shared docs and English samples English only; Chinese only in zh-TW samples and `site/zh-tw/`. No money amounts in docs.

## Review Focus

1. Presenter presses [Stop Vote] in the same instant the timer stops it → exactly one `voting_stopped` event and one recorded round; the late press gets `409 not_allowed` (Task 2 test `test_time_stop_then_presenter_stop_is_not_allowed`).
2. A vote arriving inside the 1 s grace is accepted; one after it gets `not_open` (Task 2 test `test_vote_in_grace_is_accepted_after_is_not_open`).
3. `--resume` of a run whose deadline passed while the app was down → stopped on the first check; with time left → keeps the same deadline (Task 2 tests in `test_resume.py`).
4. `time_limit: true`, `time_limit: 4`, `time_limit: 20.5`, `time_limit: "30"` → errors, not silent values (Task 1 test).
5. Clear then Start again → a fresh full countdown, not the old deadline (Task 2 test `test_clear_and_start_gives_fresh_deadline`).

---

### Task 1: `time_limit` in the question file

**Files:**
- Modify: `src/simple_ars/questions.py` (`QUESTION_KEYS`, `Question`, the per-question parsing near `hide_results`/`sort_answers`)
- Modify: `.claude/skills/make-ars-questions/rules.md` (a `time_limit` row/line in the question keys part; the skill test requires every key in backticks)
- Test: `tests/test_questions.py`

**Interfaces:**
- Produces: `Question.time_limit: int | None = None`; `"time_limit"` in `QUESTION_KEYS`.

- [ ] **Step 1: Write the failing tests** in `tests/test_questions.py`

```python
def test_time_limit_parsed_and_checked():
    base = 'title: "T"\nquestions:\n  - id: q1\n    type: choice\n    title: "Q"\n    options: ["a", "b"]\n'
    qf, _ = parse_questions(base + "    time_limit: 20\n")
    assert qf.questions[0].time_limit == 20
    qf, _ = parse_questions(base)
    assert qf.questions[0].time_limit is None
    for v in ("5", "600"):
        assert parse_questions(base + f"    time_limit: {v}\n")[0].questions[0].time_limit == int(v)
    for bad in ("true", "4", "601", "20.5", '"30"', "0", "-5"):
        with pytest.raises(QuestionFileError) as err:
            parse_questions(base + f"    time_limit: {bad}\n")
        assert "time_limit must be a whole number of seconds from 5 to 600" in str(err.value)


def test_time_limit_on_text_ok_on_scoreboard_error():
    text = 'title: "T"\nquestions:\n  - id: q1\n    type: text\n    title: "Q"\n    time_limit: 30\n'
    assert parse_questions(text)[0].questions[0].time_limit == 30
    board = ('title: "T"\naudience: named\nquestions:\n  - id: q1\n    type: choice\n    title: "Q"\n'
             '    options: ["a", "b"]\n  - id: b\n    type: scoreboard\n    title: "S"\n    time_limit: 30\n')
    with pytest.raises(QuestionFileError) as err:
        parse_questions(board)
    assert "time_limit is not allowed on a scoreboard" in str(err.value)
```

(Adjust only the exception-message access if `QuestionFileError` exposes errors differently; check an existing error test in the same file.)

- [ ] **Step 2: Run** `uv run pytest tests/test_questions.py -k time_limit -v` → FAIL.
- [ ] **Step 3: Implement** in `questions.py`: add the key, the field, and validation (`isinstance(v, int) and not isinstance(v, bool) and 5 <= v <= 600`). Add `time_limit` to `rules.md` with one line: optional, whole seconds 5–600, choice/text only; at zero the vote stops by itself; countdown on screen and phones.
- [ ] **Step 4: Run** `uv run pytest -q` → all pass (including `tests/test_make_ars_questions_skill.py`).
- [ ] **Step 5: Commit** — subject: `Question files: a question can have a time_limit in seconds (5 to 600)`.

---

### Task 2: Server stops the vote on time

**Files:**
- Modify: `src/simple_ars/state.py` (`Session` + `to_dict`/`from_dict`, `Engine.action` stop branch → `_stop(by)`, new `check_deadline`, `time_left_ms`, `clock`, `vote()` calls `check_deadline()` first)
- Modify: `src/simple_ars/app.py` (`presenter_payload`, `/api/q/{token}/state`; call `engine.check_deadline()` at the start of both handlers, under the lock where they already take it, or before building the body)
- Modify: `src/simple_ars/__main__.py` (background tick task)
- Test: `tests/test_state.py`, `tests/test_api.py`, `tests/test_resume.py`, `tests/conftest.py` (a timed fixture)

**Interfaces:**
- Consumes: `Question.time_limit` (Task 1).
- Produces:
  - `GRACE_SECONDS = 1.0` in `state.py`.
  - `Engine.clock: Callable[[], datetime]` attribute, default `lambda: datetime.now().astimezone()`; tests replace it. All deadline math uses `self.clock()`.
  - `Session.deadline: str | None` (ISO, same format as `started_at`), saved/loaded.
  - `Engine.check_deadline() -> bool` — stops with `by="time"` if voting and `clock() >= deadline + GRACE_SECONDS`; returns True if it stopped.
  - `Engine.time_left_ms() -> int | None` — `max(0, deadline − clock())` in ms while voting with a deadline, else None.
  - Presenter payload: `time_limit` (current question's, or null) and `time_left_ms` on the question payload (wherever per-question fields like state live).
  - Phone state body: `time_left_ms` key present only when this question is voting with a deadline.
  - `voting_stopped` event field `by`.

- [ ] **Step 1: Add a fixture** `engine_timed` in `conftest.py`: a run whose first question is a choice question with `time_limit: 20`, standing on q1, with `e.clock` set to a controllable fake (e.g. a small class with `.now` you advance by `timedelta`).
- [ ] **Step 2: Write the failing tests** in `tests/test_state.py`:
  - `test_start_sets_deadline_and_time_left` — after `start`, `session.deadline` is set; `time_left_ms() == 20000`; after advancing 5.5 s, `== 14500`; question without `time_limit` → `deadline is None` and `time_left_ms() is None`.
  - `test_time_stop_after_grace` — advance 20.9 s → `check_deadline()` is False, still voting; advance to 21.0 s → True, state `stopped`, last `voting_stopped` event has `by == "time"`; a named run records the round exactly as a presenter stop does.
  - `test_vote_in_grace_is_accepted_after_is_not_open` — at 20.5 s a vote succeeds; at 21.0 s a vote raises `VoteError` with code `not_open` (because `vote()` calls `check_deadline()` first).
  - `test_time_stop_then_presenter_stop_is_not_allowed` — after the timer stop, `action("stop", sid)` raises `ActionError("not_allowed")`; only one `voting_stopped` event.
  - `test_presenter_stop_early` — stop at 3 s: event `by == "presenter"`; later `check_deadline()` returns False.
  - `test_clear_and_start_gives_fresh_deadline` — stop, clear, advance 100 s, start → `time_left_ms() == 20000`.
- [ ] **Step 3: Write the failing tests** in `tests/test_resume.py`:
  - `test_resume_keeps_deadline` — snapshot during voting with 12 s left, resume into a new Engine with the same fake time → `time_left_ms() == 12000`.
  - `test_resume_after_deadline_stops_on_first_check` — resume with the fake clock past `deadline + 1 s` → `check_deadline()` True, state stopped.
- [ ] **Step 4: Write the failing tests** in `tests/test_api.py`:
  - `test_time_left_in_presenter_and_phone_state` — presenter payload has `time_limit == 20` and `time_left_ms` int while voting, null when idle; phone state has `time_left_ms` while voting and no such key (or null) when idle or for a question without `time_limit`.
  - `test_state_request_after_grace_shows_stopped` — advance the fake clock past the grace; the next phone state request reports `status == "stopped"` (lazy check, no background task in tests).
- [ ] **Step 5: Run** `uv run pytest -q` → the new tests FAIL.
- [ ] **Step 6: Implement.** Move the stop branch of `action()` into `_stop(self, by: str)` and call it from both places; `check_deadline` must call `_changed()` (via `_stop` path) so pollers get a new `v`. In `__main__.py` add a side task: `while True: await asyncio.sleep(0.25); async with lock: engine.check_deadline()` — use the same lock object the app uses (find how `create_app` receives/creates it and share it; if the lock lives only inside `create_app`, expose it the smallest way, e.g. `app.state.lock`).
- [ ] **Step 7: Run** `uv run pytest -q` → all pass.
- [ ] **Step 8: Commit** — subject: `Timed questions: the vote stops by itself when the time is up (1 second of grace for slow phones)`.

---

### Task 3: Countdown on the presenter screen and phones

**Files:**
- Modify: `src/simple_ars/i18n.py` (phone strings `time_left` and `time_left_min`, or one key with a `{t}` placeholder — en: "{t} s left" / "{t} left"; zh-TW: "還剩 {t} 秒" / "還剩 {t}")
- Modify: `src/simple_ars/static/present.js`, `src/simple_ars/static/app.css`
- Modify: `src/simple_ars/static/audience.js`, `src/simple_ars/static/audience.css`, `src/simple_ars/static/audience.html` (only if a new element is needed)
- Test: `tests/test_api.py` (strings present in `ui`), plus a manual browser check script in the scratchpad (not committed)

**Interfaces:**
- Consumes: presenter `time_limit`, `time_left_ms`; phone `time_left_ms` (Task 2).

- [ ] **Step 1: Write the failing test** `test_time_left_strings` in `tests/test_api.py`: the phone `ui` (from `?ui=1` or `/api/meta`) for `en` and `zh-TW` contains the new key(s) with the exact texts above.
- [ ] **Step 2: Implement the shared client logic** in each page (one JS module per page, so each has its own copy): when a fresh (200) response carries `time_left_ms`, record `rtt = performance.now() − requestStart` and set `localDeadline = performance.now() + time_left_ms − rtt / 2`; a 304 keeps the last `localDeadline`; when the response has no `time_left_ms` (not voting / no limit) clear it. A 200 ms interval redraws `Math.max(0, Math.ceil((localDeadline − performance.now()) / 1000))` formatted as `12` or `m:ss`. Stop the interval when there is no deadline; on the phone also stop while `document.hidden`.
- [ ] **Step 3: Presenter screen:** a large countdown next to [Stop Vote] while voting (stage is a fixed 1280×720; keep clear of results and the code/QR chip; ≥ 48 px digits). Last 5 s: amber warning color. At 0 it shows 0 until the stopped state arrives.
- [ ] **Step 4: Phone:** a small line under the question while voting, whether or not the guest has answered; gone once stopped. Text color secondary; no animation.
- [ ] **Step 5: Run** `uv run pytest -q` → all pass; `node --check` both JS files.
- [ ] **Step 6: Browser check** (scratchpad script, `uv run --with playwright python …`, `--no-tunnel --port 8765 --new-session` on a temp copy of a sample with `time_limit: 8`): start the vote, read the presenter and phone countdown text at ~1 s and ~4 s (they should match within 1), wait until the presenter shows the stopped state without pressing Stop. Take one screenshot of each during the countdown. Stop the server and delete the run folder it made.
- [ ] **Step 7: Commit** — subject: `Timed questions: a countdown on the presenter screen and on every phone`.

---

### Task 4: Skill, samples and docs

**Files:**
- Modify: `.claude/skills/make-ars-questions/SKILL.md` (offer a time limit for quiz/party questions, e.g. "Should answers be timed? e.g. 20 seconds"; never required)
- Modify: `questions/sample-quiz.yaml`, `questions/sample-quiz.zh-TW.yaml` (`time_limit: 20` on each choice question), `questions/sample-party.yaml`, `questions/sample-party.zh-TW.yaml` (`time_limit` on at least one question)
- Modify: all six `questions/sample*.yaml` headers: add `time_limit:` to the "Each question" key list (EN in English samples, Traditional Chinese in zh-TW samples), and add it to the "Not used in this sample" line where unused (`sample.yaml`, `sample.zh-TW.yaml`)
- Modify: `docs/user-manual.md` (question table row + a short "Timed questions" note in §4), `README.md` (one line), `site/index.html` + `site/zh-tw/index.html` (one line each where per-question features are listed), `docs/design-plan.md` (session `deadline`, payload fields, grace), `docs/decisions.md` (new row Q38 after Q37), `CHANGELOG.md` (`## Unreleased` line), `CLAUDE.md` (one status sentence)
- Test: existing `tests/test_questions.py` sample tests and `uv run simple-ars --check` on each sample

- [ ] **Step 1:** Edit the files above. Header wording to use: EN `time_limit:    optional, whole seconds from 5 to 600 (choice and text). A countdown shows on the screen and on phones; at zero the vote stops by itself. [Stop Vote] still ends it early.` zh-TW `time_limit：    選填，5 到 600 的整數秒數（選擇題與文字題）。投影畫面和手機會顯示倒數，時間到自動停止投票；也可以提早按「停止投票」。` Keep the header's column alignment.
- [ ] **Step 2: Run** `for f in questions/sample*.yaml; do uv run simple-ars --check $f; done` → six `OK:` lines; `uv run pytest -q` → all pass.
- [ ] **Step 3: Commit** — subject: `Timed questions: the samples, the skill and the docs explain time_limit`.
