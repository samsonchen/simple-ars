# Vote time limit (auto Stop Vote) — design

Approved in conversation by Samson, 2026-12-09 ("Good plan. go ahead.").

## Intent

A presenter can give some questions a time limit in seconds. When they press [Start Vote], a countdown runs on the presenter screen **and on every phone**. The presenter can still press [Stop Vote] early; otherwise the vote stops by itself when the time is up. Typical use: quiz and party-game questions, where a visible clock feels fair and keeps the pace, and talks where the presenter wants to move on without watching the clock.

Samson's words on accuracy: "Since this is a self-hosted tool, we are not necessary to guarantee the accuracy of the response time, but I just want to make it as good as possible."

## Goals

- Optional per-question key `time_limit` (seconds). Questions without it behave exactly as today.
- Countdown on the presenter screen and on phones, as close to each other as the network allows.
- At zero the server stops the vote by itself, the same way [Stop Vote] does (final AI grouping, sort_answers, fastest-guests podium, quiz results on phones, round recorded for scores).
- [Stop Vote] still works any time during the countdown.

## Non-goals

- No per-guest timing rules (no "answer within N seconds to score"). Answer times stay what they are today: server arrival time minus `started_at`.
- No pause/extend button. No sounds (the audience page must not play sound; design-plan constraints).
- No countdown on scoreboard items, the title page or idle questions.
- No change to polling intervals (phones 2 s, presenter 1 s; decisions.md Q3).

## Anti-goals

- A phone's own clock must never decide anything (phone clocks can be minutes off).
- The presenter page in the browser must not be what stops the vote (laptop can sleep, tab can be hidden). The server stops it.
- Must not break the 304/ETag polling or make the audience page noticeably bigger (<50 KB rule).

## Approaches considered

1. **Presenter page stops the vote** when its local countdown hits zero (sends `stop`). Simple, but fails if the tab is hidden, throttled or the laptop display sleeps; phones would not know the deadline. Rejected.
2. **Server deadline, clients count down locally from "time left" (chosen).** The server stores the deadline and stops the vote itself; every state payload carries the milliseconds left; each client starts a local countdown from that value, corrected by half its request round trip, and re-syncs on every fresh (200) response.
3. **Server deadline as an absolute timestamp sent to clients.** Clients compare with their own clock — wrong by the phone's clock skew. Rejected.

## The design (decided)

### Question file

- New question key `time_limit`: an integer number of seconds, **5 to 600**. YAML booleans and non-integers are errors. Allowed on `choice` and `text`; on `scoreboard` it is an error.
- Errors (same style as other question errors, with the question id/line as the loader already does):
  - `time_limit must be a whole number of seconds from 5 to 600`
  - `time_limit is not allowed on a scoreboard`
- `--check` output does not change beyond these errors.

### Server (state.py, app.py, __main__.py)

- On `start` for a question with `time_limit`, the session stores `deadline` = now + time_limit (wall-clock ISO timestamp, same format as `started_at`, so it survives `state.json` and `--resume`).
- **Grace:** the server keeps accepting votes for **1.0 s after the deadline** (`GRACE_SECONDS = 1.0`), then stops the vote. Screens show 0 at the deadline; the grace only absorbs network delay for answers tapped at the last moment.
- Stopping on time runs exactly the same code path as the presenter's `stop` (refactor the stop branch into one method). The `voting_stopped` event gets `by: "presenter"` or `by: "time"`.
- `Engine.check_deadline()` stops the vote if `now >= deadline + GRACE`. It is called:
  - by a small background task in `__main__.py` every 0.25 s, under the same `asyncio.Lock` as the API;
  - at the start of `vote()` and when building presenter/phone state payloads (so behavior is right even between ticks and in tests without the task).
- Any vote rejected after the stop gets the existing closed/not-voting error, which the phone already shows ("voting has closed").
- **Resume:** `Session.to_dict/from_dict` carry `deadline`. A resumed run whose deadline has passed is stopped on the first check (within 0.25 s of start). A laptop that slept past the deadline is likewise stopped on wake.
- `Clear` → new session → idle; pressing Start again sets a fresh deadline. Prev/Next are not allowed while voting (unchanged), so a countdown never runs on a question the presenter has left.
- **Payloads:**
  - Presenter state: `time_limit` (seconds or null) for the current question, and `time_left_ms` (integer ≥ 0, `max(0, deadline − now)`) while voting with a deadline, else null.
  - Phone question state (`/api/q/{token}/state`): `time_left_ms` while this question is voting with a deadline, else absent/null.
  - **ETag:** unchanged (`v`-based). A 304 means "nothing changed", so the client keeps counting from its last fresh value. Start/Stop bump `v`, so the first poll after Start is always a 200 carrying `time_left_ms`.

### Clients

- Each client measures the round trip of the poll that returned `time_left_ms` and sets a local deadline: `performance.now() + time_left_ms − rtt/2`. It redraws the number about every 200 ms from that local deadline, and re-syncs on every 200 response that carries `time_left_ms`. It never uses `Date.now()` against server times.
- Display: whole seconds, rounded up (`ceil`), never below 0. Under 60 s: `12`; from 60 s: `m:ss` (`1:30`).
- **Presenter screen:** a large countdown next to [Stop Vote] while voting; it turns the existing warning color for the last 5 seconds. At 0 it stays at 0 until the server's stop arrives (≤ ~1.25 s grace + one poll).
- **Phone:** a small line under the question while voting: "12 s left" / "還剩 12 秒" (`1:30 left` / `還剩 1:30` from 60 s). Shown whether or not the guest has answered. Gone once stopped. No animation, no sound. Hidden tab: the phone page already stops polling; on return it re-syncs from the next 200 (or keeps counting from its local deadline after a 304, which is still right because `performance.now()` keeps running).
- New UI strings in `i18n.py` (English and Traditional Chinese only).

### Skill, samples, docs

- `/make-ars-questions`: `rules.md` documents `time_limit` (the skill test requires every key in backticks); SKILL.md may offer it, especially for quiz/party questions ("Should answers be timed? e.g. 20 seconds").
- Samples: the quiz samples (en, zh-TW) use `time_limit` on their questions (e.g. 20 s); the party samples on at least one question. Every sample header (all six) explains `time_limit` and lists it under "Not used in this sample" where unused (Samson: every header explains all keys).
- User manual (question table + a "Timed questions" note in §4), README (one line), website EN + zh-TW (one line), design-plan (state + API), decisions.md Q38, CHANGELOG `## Unreleased` line, CLAUDE.md status sentence.

## Left to the builder

- Exact placement/size of the presenter countdown within the 1280×720 stage, as long as it is clearly visible next to [Stop Vote] and does not cover results or the QR/code chip.
- How the background task is wired (its own task in `__main__.py`, or part of an existing loop), as long as it runs under the engine lock and is cancelled on Ctrl-C with the other side tasks.
- Whether the sessions.csv gets a `stopped_by` column (optional; the event log is required).
- Test design, following existing patterns (fake time via an injectable clock is preferred over sleeping).

## Calls made after the builder check

- Hot reload is not built yet (CLAUDE.md status). When it is: editing `time_limit` on a question that is voting leaves the running deadline alone; the new value applies from the next Start. (My call; minor.)
