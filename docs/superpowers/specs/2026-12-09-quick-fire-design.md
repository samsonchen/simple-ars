# Quick-fire questions (快問快答) — design

Agreed with Samson in conversation, 2026-12-09 ("Let's use quick-fire. Your plan is good. please go ahead."). Builds on `2026-12-09-vote-time-limit-design.md` (timed questions, on branch `time-limit`).

## Intent

A presenter wants some questions to run by themselves as quick-fire rounds: the room is warned in advance, gets a few seconds to read, then voting opens and closes on its own. Samson: "When a Question is time_limit, say Q2, After Q1 is completed, on the presenter screen, the [next question] button also need to let the audience know the next question is a 快問快答 question. So, time_limit parameter needs to be two numbers, time-to-read-the question and time-to-stop-answering the question. When [next question] button on Q1 is hit, there will be time-to-read-the question count down auto start counting. When count down reaches 0, the auto start voting, and count down time-to-vote, then auto stop voting..."

Also: the projector's timed-question line drops "Voting stops by itself at 0" ("The audience already know there will be a timer").

## Decisions

### Wording change (all timed questions)
- Before Start the projector line is just "Time limit: 20 seconds" / "限時 20 秒" (the `time_limit_short` string). Remove `time_limit_rule`.

### Question file
- `time_limit: 20` (one whole number, 5–600): unchanged — a timed question; the presenter presses [Start Vote].
- `time_limit: [10, 20]` (a YAML list of exactly two whole numbers): a **quick-fire** question. First number = reading time, **3 to 60** s; second = answering time, **5 to 600** s.
- `Question.time_limit` stays the answering seconds; new `Question.read_time: int | None` (None unless quick-fire). `Question.quick_fire` may be a property `read_time is not None`.
- Errors (prefixed with the question label): bad single value keeps `time_limit must be a whole number of seconds from 5 to 600`; a list that is not two whole numbers in range → `time_limit must be one number (seconds to answer, 5 to 600) or two: [seconds to read, 3 to 60, seconds to answer, 5 to 600]`; scoreboard error unchanged.

### Server
- New session state **`reading`** between `idle` and `voting`. Session field `opens_at` (ISO, same clock as `deadline`, saved in state.json).
- **Next onto a quick-fire question** (from a question or from the title page) creates the session as usual and immediately puts it in `reading` with `opens_at = now + read_time`. Event `reading_started`.
- **Previous onto a quick-fire question, or Clear on one**: the session is `idle`; nothing starts by itself.
- **[Start Vote] on a quick-fire question in `idle`** → `reading` (same as above). **[Start Vote] in `reading`** → `voting` at once ("start early"); deadline = now + time_limit.
- **When reading ends** (tick or lazy check, same `check_deadline` path): the vote starts by itself; `started_at = opens_at` and `deadline = opens_at + time_limit` (anchored to `opens_at`, so a late tick or a resume doesn't give extra time). Event `voting_started` with `by: "time"` (presenter starts: `by: "presenter"`). No grace before opening: a vote before opening gets `not_open` (phones keep options disabled during reading anyway).
- In `reading`: allowed actions are `start` only. `next`, `prev`, `stop`, `clear`, `hide_term` → `409 not_allowed` (double taps on Next can't skip the question).
- Everything that treats `idle` as "nothing has happened yet" must treat `reading` the same (no grouping, no results, no votes) — check every `state ==`/`!=` use (e.g. grouping.py `wanted()` checks `s.state == "idle"`).
- Resume: `opens_at` is restored; if reading already ended, the next check opens voting with the anchored deadline (which may then stop at once if that has passed too).
- Payloads:
  - Presenter: the question list entries get `quick_fire: true|false` (so the Next button can be labeled on any screen, including the title page); the current question gets `read_time` and `read_left_ms` (int ≥ 0 while `reading`, else null) next to `time_limit`/`time_left_ms`. Session state can be `reading`.
  - Phone state: `status` can be `reading`; `read_left_ms` present only while reading; `question.time_limit` as now, plus `question.read_time`.
  - `/api/current` `state` may be `reading` (phones follow as usual).

### Presenter screen
- **Next button label**: when the next question is quick-fire, the button reads "Next: Quick-fire ▶" / "下一題：快問快答 ▶" (new string, stacked for bilingual like other buttons). Applies on question screens, the title page and scoreboard screens.
- **Reading view**: question title, the options preview as in idle, and the time line under the title: "Voting starts in" / "開始作答倒數" + big number + shrinking bar (same look as the "Time left" line, accent color; amber in last 5 s is not needed for reading — keep it accent). Eyebrow shows "Quick-fire" / "快問快答" instead of "Voting". Footer: [Start Vote] only (starts early); no Previous/Next.
- Voting and after: as now (Time left + bar; after Stop "Time limit: 20 seconds").
- Idle quick-fire question (arrived via Previous/Clear): line "Quick-fire: 10 s to read, 20 s to answer" / "快問快答：閱讀 10 秒，作答 20 秒".

### Phone
- Idle quick-fire: line "Quick-fire: 10 s to read, 20 s to answer" / "快問快答：閱讀 10 秒，作答 20 秒" (instead of "Time limit: 20 seconds").
- Reading: the question and options shown disabled (like the waiting view) and the line "Voting starts in 7 s" / "7 秒後開始作答", counting down locally like the answer countdown (performance.now, rtt/2, re-sync on 200). When voting opens, the next poll shows the normal form and "18 s left".

### Samples, skill, docs
- Samson (2026-12-09): samples must use **both** forms. Quiz samples (en + zh-TW): 2 questions quick-fire (e.g. `[5, 20]`), the others `time_limit: 20`. Party samples (en + zh-TW): of their two timed questions, one becomes quick-fire (`[5, 20]`) and one stays `20`. Sample headers (all six) explain both forms of `time_limit`.
- Skill: rules.md documents both forms and limits (3–60 read, 5–600 answer); the SKILL.md reminder after the summary mentions quick-fire.
- Manual, README, site EN + zh-TW, design-plan, decisions.md Q39, CHANGELOG Unreleased, CLAUDE.md status.

## Left to the builder
- Exact names of new i18n keys; layout details within the existing time line.
- Whether `reading` re-uses the `deadline` field mechanics or a parallel `read_left_ms()` helper, as long as one `check_deadline()` handles both transitions under the lock.
