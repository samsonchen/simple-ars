# Named mode and quiz — design

Status: approved by Samson, 2026-12-03. Build after the NDHU talk (2026-12-04), after `--cloudflare-tunnel-config`.

## Why

A user asked for voting with names. The case behind it: a wedding where the couple plays games with the guests ("Where did the bride and groom first meet?"). Names make the game: the screen calls out the fastest correct guests and, at the end, a winner. The screen does **not** need to show every name — at a big event only a few highlights matter. The CSV files hold the complete record.

## Goals

- A question file can say the talk is **named**. Guests then type a name (anything, unchecked) once, and every answer they give carries it.
- The presenter screen shows a few names: the fastest responders on a question, and an overall ranking.
- Choice questions can have a **correct answer**. After [Stop Vote] the right option is marked, the fastest correct guests are named, and each guest's phone shows their own result.
- A ranking (scoreboard) across the whole run.
- CSV files record every answer with name, time and (for quiz questions) right or wrong.

## Non-goals

- Accounts, logins, name checks, or stopping two guests from using the same name.
- A full per-person list on the projector.
- Correct answers for text questions (free text can't be marked reliably).
- Points weighted by speed, teams, or lifelines. One point per correct answer.

## Anti-goals (a failure even if it works)

- Anonymous talks behave differently than today, or ask anyone for a name.
- A guest can see other guests' results or the full results on their phone.
- A guest can improve their score by voting fast and then changing their answer, or by a slow phone connection.
- The audience page grows past the <50 KB budget, gains a build step, or disturbs other tabs.
- Any Simplified Chinese in UI text.

## Constraints from the project

- All settled decisions in `docs/decisions.md` hold, except the one this design changes on purpose (phones show the guest's **own** result for quiz questions after Stop — Samson, 2026-12-03). It gets a new decisions.md entry.
- `product-plan.md` §"Privacy" ("No names or accounts are collected") and `shared-domain.md` ("Answers are anonymous") must be reworded: anonymous by default; a named talk collects the names guests type, stored only in `runs/` on the laptop.
- Polling only, one process, all state in memory behind the one lock, saved to `state.json` after every change so `--resume` keeps everything.
- One vote per device per round is already the rule (`already_voted`), so the first vote is final. No change needed.
- Device identity stays the `ars_did` cookie (+ `X-ARS-Device`). A name belongs to a device. A guest who clears cookies becomes a new player.
- UI strings go through `i18n.py` (English and Traditional Chinese).
- Render names with `textContent` only.

## Approaches considered

1. **Extend the existing engine (picked).** Add two run-wide stores to `Engine` — guest names and per-question round records — both in `state.json`. Record a round when it is stopped. Compute scores from those records. Add a per-device "your result" field to the existing phone state response. No new pages.
2. **Rebuild scores from `events.jsonl`.** No new state, but scoring would depend on the log format and re-reading files. Dropped: fragile.
3. **A separate game mode with its own phone and presenter pages.** Clean to read, but duplicates most of the app and works against the small-audience-page rule. Dropped.

Delivery: **two development steps, each released on its own** (Samson picked "B", 2026-12-03).

- **Step 1 — named mode:** names, fastest responders, names in the answer list and CSV, scoreboard by answers given.
- **Step 2 — quiz:** `answer:` on choice questions, reveal, phone shows own result, scoreboard by correct answers.

---

## Step 1: named mode

### Question file

New optional top-level key, placed under `language`:

```yaml
language: en
audience: named        # anonymous (default) | named
```

*My call:* the key name `audience` with values `anonymous | named`. That matches how Samson described it ("anonymous or named"). An invalid value is an error, like `language`.

### Guest names

- Name rules: `clean_text`, then 1–20 characters. Anything else is allowed (emoji, Chinese, duplicates). *My call:* the 20-character cap, so names fit in the highlight panels.
- Stored in `Engine.names: dict[device_id, str]`, saved in the snapshot, restored by `resume()`. Each set or change logs a `name_set` event (device_id, name).
- **Duplicates:** two devices with the same name are both kept. On the presenter screen the later one shows as "Amy (2)", numbered by the order the names were first set. *My call.*
- **Changing a name:** allowed at any time. It applies everywhere at once, including the scoreboard. *My call:* simple, and a guest who mistyped can fix it.
- New endpoint `POST /api/name {name}` (device from cookie/header, same rate limiter as votes). It returns `{ok, name}` or `400 invalid`. In an anonymous run it returns `409 not_named`.

### AI name check (Samson, 2026-12-03: "just let AI check it")

Names are checked by AI. There is no manual hide-a-name control.

- Each name has a check state: `pending`, `ok` or `rejected`. A new or changed name starts as `pending`.
- **Batching:** pending names are sent together in one call through the same AI backend and rules as grouping (`claude -p` or `--ai antigravity`, no tools, temp dir, schema-checked output, names passed as data with server ids `n1`, `n2`, …). It uses the same moderation standard as text answers (decisions.md Q13): reject only abusive, hateful, sexual or person-targeting names, and keep jokes. It shares the one-call-in-flight slot with grouping, waits ≥5s between calls, has a 30s timeout, and is logged to `ai_calls.jsonl`. *My call:* reuse the existing pipeline rather than a second one.
- **On the projector:** only `ok` names are shown. A `pending` or `rejected` name shows as "Guest 12", the device's join number. Most names are checked long before the first Stop, so this is rare.
- **Rejected:** the guest's phone shows "Please choose another name" and the name box. Their votes stay, because votes belong to the device. The new name goes through the check again.
- **AI unavailable** (startup check failed, or 3 failed calls in a row): names are shown unchecked, so the game still works, and the presenter status line warns "Names are not being checked". *My call:* the game matters more than a rare rude name, and the presenter knows.
- The CSV keeps every name typed, with its check state.

### Phone flow

- **Landing page (`/join` → `?joined=1`)** in a named run: after the code is accepted, show a name box with a [Join] button and a one-line notice: "Your name will be shown on the screen." The page does **not** follow the presenter to a question until a name is saved. After saving, it behaves as today.
- **Question page** in a named run, on a device with no name (it arrived by a question link, or the cookie was lost): show the same name box above the question. Voting is possible only after a name is saved.
- The question page shows a small "You: Amy · change" line. Tapping "change" reopens the name box in place.
- The phone state response (`/api/q/{token}/state`) gains `named: bool` and `me: {name}` (null if no name). `/api/meta` gains `named`.
- **Server rule:** in a named run, a vote from a device with no name is refused with `409 name_required`. The page then shows the name box.

### Round records (shared by both steps)

`Engine.records: dict[question_id, Record]`, saved in the snapshot and restored by `resume()`.

```
Record = { session_id, started_at, stopped_at,
           entries: { device_id: { option: int|None, seconds: float } } }
```

- Written when a round is **stopped** (the `stop` action), from that round's votes. `seconds` = vote `at` − round `started_at`, both server times, so a slow phone doesn't change it. Timestamps already have millisecond precision (`now_iso`).
- **A question counts once (Samson, 2026-12-03: "whatever keeps it simple; if equal, your way").** A record is written at Stop only if the question has none yet. **Clear** deletes the question's record, so the next stopped round counts. That's the presenter's deliberate "redo this one." Going back to a question and voting again leaves the existing record alone, so a replay after the answer was revealed gives no free points. In code: `setdefault` at Stop, `pop` at Clear. A round that was never started leaves no record.
- Records are kept in anonymous runs too (cheap, and they make step 2's phone result work there). Names are only shown in named runs.
- If a question is removed from the file (hot reload, or `--resume` with an edited file), its record is ignored when scoring but kept in the file.

### Presenter screen (named runs only)

- **Fastest panel**, after Stop, on choice and text questions: "Fastest: Amy 2.1s · Ben 2.4s · Chen 3.0s", top 5. It sits in the existing right-hand column under the QR code, or wherever fits the 1280×720 stage. It is never shown while voting. *My call.*
- **Text questions — [Show answers]:** each answer in the existing answer list gets its author's name. Moderated or hidden answers stay hidden as today. The word cloud itself shows no names.
- **Rude names:** handled by the AI name check above, everywhere a name reaches the projector (fastest panel, scoreboard, [Show answers] list). There is no manual hide control.

### Scoreboard

A new item type in the question list, so the presenter places it where they want, for example halfway and at the end:

```yaml
  - id: halftime-scores
    type: scoreboard
    title: "Top guests so far"
```

- It has no voting: only Previous and Next are allowed there (`Start` → `409 not_allowed`). Phones following the presenter there show the waiting message. The QR code and session code stay on screen as on every screen.
- It shows the top 10: place, name, points, and total time.
- **Ranking in step 1:** points = questions answered (counted from records). Ties go to the lower total seconds.
- It is only allowed in named runs. In an anonymous file it is a validation error with a clear message.

*My call:* a scoreboard item instead of a new button or an automatic screen. decisions.md avoids new controls, and putting it in the file lets the couple decide when the scoreboard appears.

### CSV

- `answers.csv` covers **choice and text** answers, with new columns `name`, `seconds`, `option`. `name` is blank in anonymous runs. Each run has its own folder, so changing the header doesn't break older files.
- New `names.csv` at shutdown: device_id, name, first_set_at, last_set_at.
- New `scores.csv` written when the run stops (and refreshed whenever a scoreboard item is shown): place, name, device_id, points, answered, total_seconds.

### i18n strings (English / Traditional Chinese)

New strings: "Your name", "Join", "Your name will be shown on the screen", "You: {name}", "change", "Fastest", "Top guests", "points", "Guest {n}", "Please choose another name", "Names are not being checked", plus the scoreboard column labels. No Simplified Chinese.

---

## Step 2: quiz

### Question file

Choice questions get an optional `answer`:

```yaml
  - id: where-met
    type: choice
    title: "Where did the bride and groom first meet?"
    options: ["University library", "A wedding", "Online", "Basketball court"]
    answer: 2              # the option's number, 1-based; or the exact option text
```

- Validation: a number from 1 to the option count, or text equal to one option. Not allowed on text questions or scoreboards.
- It works in anonymous runs too: the right option is marked on screen and each phone sees its own result. There are just no names or scoreboard. *My call.*
- Correctness is computed when results are shown, from the stored `option`, not stored itself. If the presenter fixes a wrong `answer` in the file and restarts with `--resume` (or by hot reload, if that exists by then), the scores correct themselves.
- *My call:* the ranking is computed once per change of `v` and cached, not once per phone poll, so 100+ phones polling every 2s don't each recompute it.

### Presenter screen

- During voting: the response count only, as today. Quiz questions behave as if `hide_results: true`, so the bars don't give the answer away. *My call.*
- After Stop: the bars appear and the correct option is highlighted with the success accent. A text label "Correct" also appears, because the design uses no icons. In named runs the panel reads "Fastest correct: …", top 5.

### Phones (changes decisions.md "no results on phones", for quiz questions only)

After Stop, the phone state response gains `you`:

```
you: { answered: bool, correct: bool, seconds: float,
       answer: "Basketball court",          # the correct option's text
       place: 4, points: 3 }                # named runs only: overall place and points so far
```

The phone shows "Correct! 2.1 s" or "Not this time. The answer was: Basketball court". In named runs it adds "You're #4 · 3 points". A guest who didn't answer sees "You didn't answer this one" and the correct answer. Phones never show counts, bars, or other guests' names.

The response is already per device (the ETag includes the device id), so this fits the current caching.

### Scoreboard (step 2 ranking)

If the run has at least one question with an `answer`, points = correct answers on those questions. Ties go to the lower total seconds on correct answers, then to more questions answered. A run without quiz questions keeps the step 1 ranking.

### CSV

`answers.csv` gains a `correct` column (yes / no / blank for questions without an `answer`). `scores.csv` gains a `correct` column.

---

## Docs to update (both steps, as each lands)

- `decisions.md`: new entries for named mode (`audience`, names per device, hide a name, scoreboard item) and for quiz (`answer`, own result on phones after Stop — the deliberate change to "no results on phones").
- `product-plan.md` privacy line, `shared-domain.md` §8 wording.
- `design-plan.md`: question file (§5), state and snapshot, API, screens.
- `user-manual.md` and `docs/questions.sample.yaml`. One sample file per use, so the presenter picks the one that fits (Samson, 2026-12-07): `questions/sample.yaml` stays the simple talk questionnaire (anonymous), `questions/sample-party.yaml` is the party game (step 1, answers added in step 2), `questions/sample-quiz.yaml` is an anonymous quiz (step 2). README and the user manual get a "Pick a sample" table. `docs/questions.sample.yaml` is unchanged.
- README, if it lists file keys.
- `site/` screenshots can be refreshed later. They are not part of either step.

## Timing

Built after the NDHU talk on 2026-12-04, not before (Samson, 2026-12-03). 0.3.0 stays as it is for that talk.

## Party extras (added 2026-12-07, Samson)

Named mode is for parties, so it must be fun. These three are presenter-screen only: no icons, no sound, no new buttons.

- **Lobby name wall:** in named runs the title page shows "{n} guests" and the names of the guests who joined (only names that may be shown: checked `ok`, or unchecked when the name check is off), newest last, at most 30. A name that appears since the last poll fades in.
- **Podium-style fastest panel:** after Stop, the fastest names appear one at a time from 5th to 1st, with 1st place larger. To make room, the QR code in the right-hand column is smaller while it shows (it stays visible).
- **Scoreboard countdown reveal:** on arriving at a scoreboard item, places 10 to 4 appear together, then 3, 2 and 1 one at a time about 0.8 s apart, with 1st place larger. It runs once per arrival. Later changes (a guest renames) update the rows without replaying it.

## Releases

Each step ends with tests passing, one commit per finished change (plain-words subjects), and a release when Samson says so (0.9.0 was out before this work started): step 1, named mode, is a **major** release, `tools/release.py major` → 1.0.0 (Samson, 2026-12-07); step 2, the quiz, is a minor release, `tools/release.py minor` → 1.1.0.

## Left to the builder

- Exact layout of the fastest panel and the scoreboard on the 1280×720 stage, following the Course Deck tokens (light theme, no icons).
- Phone wording beyond the strings listed, and the Chinese translations.
- Test layout: engine-level tests for names, records, Clear replacing a record, resume keeping names and records, scoring and tie-breaks; API tests for `name_required`, `/api/name`, and the `you` field appearing only after Stop.
