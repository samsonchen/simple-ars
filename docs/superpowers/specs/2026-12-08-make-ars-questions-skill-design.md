# Design: one Claude skill that makes a presenter's question file

Date: 2026-12-08. Decided with Samson in conversation the same day.

## Why

Writing a question file by hand means learning YAML and its rules (quoted codes, ids, `answer:` counting from 1, scoreboards only in named files). Most presenters would rather say what they want. simple_ars should reach more international users, so the easier path must be easy to find, mainly on the website, in English and in Traditional Chinese.

## What it is

One skill, `make-ars-questions`, that turns a presenter's idea into a valid `questions/<name>.yaml`. Samson: **one skill only**, kept simple; no family of skills.

It works two ways, in the same conversation if the presenter likes:

- **Describe it.** "A 6-question wedding game, two scoreboards, a few questions about how the couple met." The skill drafts the whole file, then asks only what is missing.
- **Step by step.** The skill asks one thing at a time: what the event is (talk, party, quiz), the language, the title, then the questions one by one, then where scoreboards go (party).

Where questions come from (Samson, option b):

- **The skill may draft questions** from a topic, slides, a PDF or notes the presenter gives it. The presenter reviews and edits before anything is saved.
- **When the presenter brings their own questions**, the skill first asks once: "Keep your wording exactly, or may I suggest improvements?" If suggestions are allowed, it shows each change next to the original and the presenter keeps or drops each one. If not, it keeps the wording exactly and changes only what the file format requires (for example more than 8 options), saying what it changed and why.
- **Facts about real people are never made up.** For a party about a couple or a team, correct answers come from the presenter. The skill may suggest question ideas ("Where did they first meet?") but asks for the answer.

## Goals

- A presenter with no YAML knowledge gets a file that loads on the first try.
- Works in: Claude Code (terminal), the Claude Desktop Code tab, Claude Cowork, and Claude Desktop / claude.ai chat (uploaded zip).
- Talk, party and quiz files in English, Traditional Chinese or both.
- The website and README make this the first thing a new presenter sees about writing questions.

## Non-goals

- No editing questions from the web UI (decisions.md: the YAML file is the only source).
- No preview of the projector or phone screens; the presenter tries the file with `--no-tunnel` as today.
- The skill does not start the talk; it prints the command.
- No Claude Code plugin or marketplace (approach B, not chosen).
- Not a separate skill per kind of event.

## Anti-goals (failure even if it "works")

- A saved file that fails to load.
- Simplified Chinese in anything the skill writes.
- Invented correct answers about real people.
- The presenter's own wording silently changed.
- An existing file (a sample or the presenter's earlier file) overwritten without asking.

## Approaches considered

- **A. Skill in the repo, plus a zip on the website (chosen by Samson).** The skill lives at `.claude/skills/make-ars-questions/`, so anyone who cloned simple-ars gets `/make-ars-questions` in Claude Code and the Desktop Code tab. The website's deploy packs the skill with the samples into a zip that the site links for Desktop chat and Cowork. No zip in git; the download always matches main.
- **B. Claude Code plugin in a marketplace.** One-command install without cloning, but simple-ars users clone the repo anyway to run the app; adds a manifest and marketplace to maintain; Desktop chat still needs a zip. Not chosen.
- **C. A `simple-ars new` terminal command that calls `claude -p`.** Can't work in Desktop or Cowork, and a conversation through a terminal command is awkward. Dropped.

## How it is built (decided)

### 1. `simple-ars --check FILE`

A new flag on the existing command: `simple-ars --check questions/x.yaml` (the question file stays the positional argument; `--check` is a plain on/off flag, so either order works). It runs the same `load_questions` the app runs at startup, which already returns `(QuestionFile, warnings)`, then exits without starting a server, tunnel or AI. The kind comes from what the loader already gives: `QuestionFile.named` → party, `QuestionFile.has_quiz` → quiz, neither → talk. No loader change is needed.

- Valid: prints one line, e.g. `OK: questions/my-party.yaml: 6 questions (party, quiz), language en`, plus any warnings, exit 0. The kind in brackets is `talk`, `party` (named) and/or `quiz` (has an `answer:`).
- Invalid: prints the same error list as startup today (`Question file … has errors:` and `  - …` lines), exit 2.
- It ignores the run options (`--port`, tunnel, resume, AI); it never asks the resume question.
- Useful to presenters on its own after hand edits; documented in the manual.

### 2. The skill folder

```
.claude/skills/make-ars-questions/
  SKILL.md      the instructions: the two ways of working, the flow, the rules on wording and facts, saving and checking
  rules.md      the question-file rules, written for the skill (one source; see "Keeping it in step")
```

- `SKILL.md` front matter: `name: make-ars-questions`, and a `description` under 200 characters that says when to use it (make or edit a simple_ars question file, for a talk, party or quiz).
- **Examples are the samples.** In the repo the skill reads `questions/sample*.yaml` (six files: English and `.zh-TW`). In the zip they are copied into `examples/`. SKILL.md says to look in `examples/` next to it, or else in `questions/` of the simple-ars folder.
- **Language.** The skill talks in the presenter's language. The file's `language` follows the audience: `en`, `zh-TW` or `bilingual`; it asks if unclear. It starts from the English or the `.zh-TW` sample to match. Anything the skill drafts is in English or Traditional Chinese (Taiwan), never Simplified Chinese. A presenter's own wording is kept as given.
- **Before saving** it shows a plain-text summary: title, code, language, audience, then each question with its type, options and which one is correct.
- **Saving.** Where it can write files (Claude Code, Desktop Code tab, Cowork with the simple-ars folder), it saves `questions/<name>.yaml`, with a name from the title (lowercase, hyphens). It never overwrites an existing file without asking, and never writes over a sample. Where it cannot (Desktop / claude.ai chat), it gives the file for download and says to put it in `questions/`.
- **Checking.** Where it can run commands in the simple-ars folder, it runs `uv run simple-ars --check questions/<name>.yaml` and fixes any error until it passes. Where it can't, it checks against `rules.md` itself and tells the presenter to run the check, or to start the app, which prints the same errors.
- **At the end** it prints how to try it: `uv run simple-ars questions/<name>.yaml --no-tunnel`.
- **What "only what the format requires" means** (the loader in `questions.py` is the authority; `rules.md` lists these): title 1–200 characters; subtitle up to 200; options 2–8, each 1–80 characters; `sort_answers` 1–200 characters; id `[a-z0-9-]{1,40}` and unique; code exactly 4 digits, quoted; at most 200 questions; `answer` only on choice questions; scoreboards only with `audience: named`. When the presenter's own wording breaks one of these, the skill says which rule and proposes the smallest change; it does not save until the presenter agrees.
- It keeps a session `code` the presenter gives; otherwise it proposes a 4-digit one (quoted) and says so.

### 3. Keeping it in step with the app

- A test (`tests/test_make_questions_skill.py`) loads every fenced ```yaml block in `SKILL.md` and `rules.md` through `parse_questions` and expects no errors. A block meant to show a mistake is marked with a `# wrong:` first line and must fail.
- The same test checks the front matter (`name`, `description` length) and that every rule key the loader accepts (top-level keys and question keys in `questions.py`) is mentioned in `rules.md`, so a new key can't be added without the skill learning it.

### 4. The zip

- `tools/pack_skill.py` (standard library only) writes `site/downloads/make-ars-questions.zip`: a top folder `make-ars-questions/` with `SKILL.md`, `rules.md` and `examples/` (the six samples). In Desktop chat and Cowork the skill has no repo, so `rules.md` and `examples/` are all it has; they must be enough on their own. Builder: before writing the website's install steps, confirm the current upload place and zip layout in Claude's help pages (at the time of writing: a zip whose root is the skill folder, uploaded under Settings → Capabilities → Skills) and match them.
- `site/downloads/` is git-ignored. `.github/workflows/pages.yml` runs `python3 tools/pack_skill.py` before uploading `site/`, and its trigger paths add `.claude/skills/**`, `questions/sample*.yaml` and `tools/pack_skill.py`.
- A test runs the pack script into a temp folder and checks the zip's file list.
- Locally the download link is broken until someone runs `python3 tools/pack_skill.py`; that is fine (the site is only published by the workflow).
- `.claude/` is not git-ignored, so `.claude/skills/make-ars-questions/` is committed with the code and comes with `git clone`.

### 5. Website, README, manual

- **Website, both pages** (`site/index.html`, `site/zh-tw/index.html`):
  - Hero: one line, e.g. "Don't want to write YAML? Tell Claude what you want, and it writes the question file." (Chinese page: its own wording.)
  - A new section, `#make-ars-questions`, near the top (before the quick start's "write your own questions" step): what it does in three short points, the two ways of working, a short example conversation as text, and how to get it in each app (Claude Code: already there after `git clone`, type `/make-ars-questions`; Desktop / Cowork: download the zip, upload it under Settings → Capabilities → Skills).
  - Quick start's "Write your own questions" step: a first sentence pointing to `/make-ars-questions`, then the copy-a-sample way.
  - A nav link to the new section.
- **README**: a short "Make your question file with Claude" paragraph at the top of the quick start's question-file part; the "Pick a sample" table stays.
- **User manual §2**: opens with "The easiest way" (the skill, per app) and `--check`; the hand-written way follows unchanged.
- **CHANGELOG** `## Unreleased`: one line. **CLAUDE.md** Status: one sentence.
- Shared docs in English only; Chinese only on the zh-tw page (Samson, 2026-12-08).

## Left to the builder

- The exact wording of SKILL.md, rules.md and the website text, within the rules above (plain, short, no money amounts, no emoji).
- How SKILL.md orders its steps, as long as both ways of working and every rule above are covered.
- The look of the new website section, using the site's existing styles.
