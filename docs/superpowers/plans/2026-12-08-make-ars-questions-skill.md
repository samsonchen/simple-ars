# make-ars-questions Skill Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One Claude skill, `/make-ars-questions`, that writes a presenter's simple_ars question file (by description or step by step), plus `simple-ars --check`, a downloadable zip for Desktop/Cowork, and website/README/manual sections that make it the easy way in.

**Architecture:** `--check` is a flag in `src/simple_ars/__main__.py` that reuses `load_questions` and exits. The skill is two Markdown files in `.claude/skills/make-ars-questions/`; its examples are the six `questions/sample*.yaml` files. `tools/pack_skill.py` zips the skill plus the samples; the Pages workflow runs it before upload. Tests keep the skill's YAML and key list in step with the loader.

**Tech Stack:** Python 3.12 (argparse, zipfile, stdlib only for the pack script), pytest, plain HTML/CSS site, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-08-make-ars-questions-skill-design.md`

## Global Constraints

- Skill name exactly `make-ars-questions`; folder `.claude/skills/make-ars-questions/`; zip `site/downloads/make-ars-questions.zip` with top folder `make-ars-questions/`.
- One skill only. Files in it: `SKILL.md`, `rules.md` (repo); the zip adds `examples/` with the six samples.
- `SKILL.md` front matter: `name: make-ars-questions`, `description` under 200 characters.
- Skill files, README, manual and the English site are English only; Chinese only on `site/zh-tw/index.html` (Samson, 2026-12-08). Anything the skill drafts: English or Traditional Chinese (Taiwan), never Simplified Chinese.
- Skill rules: ask "keep your wording exactly, or may I suggest improvements?" when the presenter brings questions; show suggestions next to the original; never invent correct answers about real people; never overwrite an existing file or a sample without asking; show a plain-text summary before saving; run `uv run simple-ars --check questions/<name>.yaml` where it can and fix until it passes; end with `uv run simple-ars questions/<name>.yaml --no-tunnel`.
- Format limits the skill states (from `questions.py`): title 1–200 chars; subtitle ≤200; options 2–8, each 1–80 chars; `sort_answers` 1–200; id `[a-z0-9-]{1,40}`, unique; code exactly 4 digits, quoted; ≤200 questions; `answer` only on choice; scoreboards only with `audience: named`.
- `--check` output: valid → `OK: <path>: <n> questions (<kinds>), language <lang>` on stdout, then warnings as `  warning: <text>`, exit 0; kinds = `talk` when neither named nor quiz, else `party` and/or `quiz` joined with `, `. Invalid → the existing startup error lines on stderr, exit 2.
- Plain-words commit subjects (they become changelog lines), ending with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Never push. No money amounts in docs. No emoji.

## Review Focus

- A file with only warnings (a retired per-question `code`) → `--check` prints OK plus the warning, exit 0. Test in Task 1.
- A missing file or broken YAML → `--check` prints the error, exit 2, no traceback. Test in Task 1.
- A sample renamed or added → the pack script must not silently ship the wrong examples. Test in Task 3 (exact six names).
- Chinese slipping into the shared skill files → test in Task 2 (no CJK characters in `SKILL.md`/`rules.md`).
- The zh-TW site linking the zip with the wrong relative path → Task 4 check (`../downloads/make-ars-questions.zip`).

---

### Task 1: `simple-ars --check`

**Files:**
- Modify: `src/simple_ars/__main__.py` (`parse_args`, `main`)
- Test: `tests/test_cli.py`

**Interfaces:**
- Produces: CLI `simple-ars --check FILE` (flag `--check`, `store_true`; positional `questions` unchanged), output and exit codes as in Global Constraints.

- [ ] **Step 1: Write the failing tests** (call `main([...])` and read `capsys`):

```python
def test_check_ok_talk(capsys)          # questions/sample.yaml → exit 0, out starts "OK: questions/sample.yaml: 6 questions (talk), language en"
def test_check_ok_party_quiz(capsys)    # questions/sample-party.yaml → "(party, quiz)"; sample-quiz.zh-TW.yaml → "(quiz), language zh-TW"
def test_check_warning_still_ok(tmp_path, capsys)  # a question with code: "1234" → exit 0, "  warning: " line present
def test_check_errors_exit_2(tmp_path, capsys)     # scoreboard in anonymous file → SystemExit(2), stderr has "scoreboard items need `audience: named`"
def test_check_missing_file_exit_2(tmp_path, capsys)  # nonexistent path → SystemExit(2), no traceback
def test_check_starts_nothing(monkeypatch, capsys)    # patch uvicorn.run / tunnel start to raise; --check on a sample still exits 0
```

(Check the exact question count of `questions/sample.yaml` when writing the test.)

- [ ] **Step 2: Run** `uv run pytest tests/test_cli.py -v` → the new tests FAIL.
- [ ] **Step 3: Implement.** After `load_questions` succeeds in `main`, if `args.check`: print the OK line and warnings, `sys.exit(0)` before anything else runs (no runs dir, no resume prompt, no tunnel, no AI). Help text: "check the question file and exit; starts nothing".
- [ ] **Step 4: Run** `uv run pytest -q` → PASS.
- [ ] **Step 5: Commit** `New: simple-ars --check FILE checks a question file and exits without starting anything`.

---

### Task 2: The skill

**Files:**
- Create: `.claude/skills/make-ars-questions/SKILL.md`, `.claude/skills/make-ars-questions/rules.md`
- Test: `tests/test_make_ars_questions_skill.py`

**Interfaces:**
- Consumes: Task 1 `--check`; `simple_ars.questions.parse_questions(text) -> (QuestionFile, warnings)`, `TOP_KEYS`, `QUESTION_KEYS`, `QuestionFileError`.
- Produces: the two files (Task 3 zips them).

- [ ] **Step 1: Write the failing tests:**

```python
SKILL = Path(".claude/skills/make-ars-questions")
def test_front_matter()              # SKILL.md starts with ---; name == "make-ars-questions"; 0 < len(description) < 200
def test_yaml_blocks_load()          # every ```yaml block in SKILL.md and rules.md: parse_questions passes with no warnings,
                                     # except blocks whose first line starts with "# wrong:", which must raise QuestionFileError
def test_rules_mention_every_key()   # every key in TOP_KEYS | QUESTION_KEYS appears in rules.md as `key`
def test_rules_state_the_limits()    # rules.md contains "200", "2–8", "80", "[a-z0-9-]{1,40}", "4 digits", "audience: named"
def test_english_only()              # no character in U+3400–U+9FFF in SKILL.md or rules.md
def test_skill_points_to_examples()  # SKILL.md mentions "examples/" and "questions/sample"
```

- [ ] **Step 2: Run** `uv run pytest tests/test_make_ars_questions_skill.py -v` → FAIL (files missing).
- [ ] **Step 3: Write `rules.md`**: the question-file reference for the skill: top-level keys, question keys, the three kinds (talk / party with `audience: named` and scoreboards / quiz with `answer:`), languages, every limit in Global Constraints, the six sample names and what each is for, one complete valid example per kind, and at least one `# wrong:` example. Source of truth: `src/simple_ars/questions.py` and `docs/user-manual.md` §2 and §4.
- [ ] **Step 4: Write `SKILL.md`** covering, in this order: when to use it; first message (offer: describe it, or go step by step; talk in the presenter's language); describe-it path (draft whole file, ask only what's missing); step-by-step path (event kind → language → title/subtitle/code → questions one at a time → scoreboards for a party); presenter's own questions (the keep-or-improve question, side-by-side suggestions, format-only fixes explained and agreed before saving); drafting from topic/slides/PDF/notes; never inventing correct answers about real people; language rules; start from the matching sample (English or `.zh-TW`) in `examples/` next to SKILL.md, else `questions/` in the simple-ars folder; plain-text summary before saving; saving (`questions/<name-from-title>.yaml`, never overwrite without asking, never a sample; in chat apps that can't write files, give the file to download and say to put it in `questions/`); checking with `--check` until it passes (or tell the presenter to run it); the closing run command. Keep it short: aim for under 150 lines.
- [ ] **Step 5: Run** `uv run pytest -q` → PASS.
- [ ] **Step 6: Try it** (needs network; run with the sandbox disabled; skip with a note in the report if refused): `claude -p "/make-ars-questions A 4-question anonymous quiz in English about password safety, each with a correct answer, code 4242. Save it as questions/try-skill.yaml and check it." --permission-mode acceptEdits`, then `uv run simple-ars --check questions/try-skill.yaml` → OK. Paste the file into the report, then delete `questions/try-skill.yaml`.
- [ ] **Step 7: Commit** `New: the /make-ars-questions skill writes a question file with you, by description or step by step`.

---

### Task 3: The zip and the deploy

**Files:**
- Create: `tools/pack_skill.py`
- Modify: `.gitignore` (add `site/downloads/`), `.github/workflows/pages.yml`
- Test: `tests/test_pack_skill.py`

**Interfaces:**
- Consumes: Task 2 files; `questions/sample*.yaml`.
- Produces: `python3 tools/pack_skill.py [--out PATH]` (default `site/downloads/make-ars-questions.zip`), creating parent folders.

- [ ] **Step 1: Write the failing test:**

```python
def test_pack_contents(tmp_path)  # run the script with --out tmp_path/x.zip via subprocess; namelist ==
# {"make-ars-questions/SKILL.md", "make-ars-questions/rules.md"} | {f"make-ars-questions/examples/{n}" for n in
#  ("sample.yaml","sample.zh-TW.yaml","sample-party.yaml","sample-party.zh-TW.yaml","sample-quiz.yaml","sample-quiz.zh-TW.yaml")}
# and each examples/ file's bytes == the questions/ file's bytes
```

- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** with stdlib only (runs on the Actions runner's `python3` without `uv`). Fail with a clear message, exit 1, if the six expected samples or the two skill files are not all present.
- [ ] **Step 4: Workflow.** In `pages.yml` add a step `run: python3 tools/pack_skill.py` after checkout and before `upload-pages-artifact`; add trigger paths `.claude/skills/**`, `questions/sample*.yaml`, `tools/pack_skill.py`.
- [ ] **Step 5: Run** `uv run pytest -q` → PASS; `python3 tools/pack_skill.py` locally → zip written, `git status` shows it ignored.
- [ ] **Step 6: Commit** `Website: the deploy packs the /make-ars-questions skill into a zip to download`.

---

### Task 4: Website, README, manual

**Files:**
- Modify: `site/index.html`, `site/zh-tw/index.html`, `site/style.css` (only if a new style is needed), `README.md`, `docs/user-manual.md`, `CHANGELOG.md`, `CLAUDE.md`

**Interfaces:**
- Consumes: Task 1 `--check`, Task 2 `/make-ars-questions`, Task 3 zip path (`downloads/make-ars-questions.zip` from `site/index.html`, `../downloads/make-ars-questions.zip` from `site/zh-tw/index.html`).

- [ ] **Step 1: Confirm install steps.** Look up Claude's current help pages for uploading a custom skill in Claude Desktop / claude.ai and in Cowork (where in Settings, zip layout). Write down the source URLs in the report. Use what they say in all install text below.
- [ ] **Step 2: Both site pages.**
  - Hero: one line pointing to the new section ("Don't want to write YAML? Tell Claude what you want, and it writes the question file." and the Chinese page's own wording).
  - A nav link.
  - A new section `id="make-ars-questions"` placed before the quick start: what it does (three short points), the two ways, a short example conversation in a `<pre>` (English page in English, Chinese page in Traditional Chinese), and how to get it: Claude Code / Desktop Code tab (comes with `git clone`, type `/make-ars-questions`), Desktop chat / Cowork (download link, upload steps from Step 1).
  - Quick start "Write your own questions": first sentence points to `/make-ars-questions`, then the existing copy-a-sample text.
- [ ] **Step 3: README.** A short "Make your question file with Claude" paragraph right before the "Pick a sample" text; mention `--check`.
- [ ] **Step 4: Manual §2.** Open with "The easiest way" (the skill, per app, the download link `https://samsonchen.github.io/simple-ars/downloads/make-ars-questions.zip`) and "Check a file" (`uv run simple-ars --check questions/my-talk.yaml`, sample output); the rest of §2 unchanged.
- [ ] **Step 5: CHANGELOG** `## Unreleased`: one line. **CLAUDE.md** Status: one sentence (skill and `--check` on main, zip built by the Pages deploy); add `--check` to the command block.
- [ ] **Step 6: Verify.** `uv run pytest -q` → PASS. Open both pages in a browser (Playwright screenshot into the scratchpad is fine) and check the new section, the nav link and that the zh-TW download href is `../downloads/make-ars-questions.zip`. No Chinese on the English page or in README/manual beyond what was there.
- [ ] **Step 7: Commit** `Website, README and manual: the easy way to make a question file is to ask Claude with /make-ars-questions`.
