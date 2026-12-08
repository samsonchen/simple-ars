# Presenter Theme Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An optional `theme:` block in the question file (accent, background, text, font, logo) restyles the presenter screen and the phone pages, with warnings (never errors) for hard-to-read colors, and the `/make-ars-questions` skill proposes themes.

**Architecture:** A new pure module `theme.py` parses and checks the block and turns three colors into the CSS custom properties both screens already use. The app serves one generated stylesheet and the logo under content-hashed, immutable URLs, and inserts a `<link>` and a `<meta name="ars-logo">` into the page HTML only when a theme is set. The front end reads the meta tag to show the logo; everything else is CSS variables.

**Tech Stack:** Python 3.12, FastAPI, PyYAML, plain CSS / ES modules (no build step, no CDNs), pytest + httpx, Playwright for screenshots.

**Spec:** `docs/superpowers/specs/2026-12-09-presenter-theme-design.md`

## Global Constraints

- A question file without `theme:` (or with `theme:` whose value is empty) must produce byte-identical page HTML and identical behavior to today.
- Color choices only ever give warnings, never errors. Errors only for: a color that is not `#rgb`/`#rrggbb`; `font` not in `sans | serif | rounded`; `logo` missing / not a file / extension not in `.png .jpg .jpeg .webp .svg` / over 1 MB (1_048_576 bytes).
- Warning for a logo over 200 KB (204_800 bytes): `theme: logo is <n> KB; phones download it once, smaller loads faster (aim for under 200 KB)`.
- Color warnings (WCAG relative luminance and contrast ratio, ratio printed with one decimal):
  - text on background < 4.5 → `theme: text on background is <r>:1, hard to read (aim for 4.5:1)`
  - accent on background < 3.0 → `theme: accent on background is <r>:1, bars and buttons fade (aim for 3:1)`
  - button text on accent < 4.5 → `theme: button text on accent is <r>:1, hard to read (aim for 4.5:1)`
  - files with any `answer:` only: accent within 30° hue AND within 0.15 HSL lightness of `#2f7d60` → `theme: accent looks like the correct-answer green; correct answers won't stand out`; same test against `#b04e2c` → `theme: accent looks like the error red; it may read as "wrong"`
  - background relative luminance < 0.2 → `theme: dark backgrounds are not fully supported; some parts stay light`
- Defaults: accent `#2c5ea8`, background `#f7f6f3`; missing `text` = `#111111` or `#f7f6f3`, whichever has more contrast on the background. Button text (`--on-accent`) = `#ffffff` or `#111111`, whichever has more contrast on the accent.
- Fixed colors never themed: correct green, terracotta, amber, and the QR code (black on white in its own white box).
- Fonts are system stacks only (no font files):
  - `serif`: `"Iowan Old Style", "Palatino Linotype", Georgia, "Songti TC", "Noto Serif TC", PMingLiU, serif`
  - `rounded`: `ui-rounded, "SF Pro Rounded", "Arial Rounded MT Bold", "Yuanti TC", "PingFang TC", "Noto Sans TC", sans-serif`
  - `sans`: today's stacks.
- Logo sizes: presenter title page ≤120 px tall and ≤360 px wide; presenter other screens ≤40 px tall and ≤160 px wide; phones ≤36 px tall and ≤60% of the column wide; `alt=""`.
- Theme CSS and logo URLs carry a content hash and are served with `Cache-Control: public, max-age=31536000, immutable` and `X-Content-Type-Options: nosniff`. SVG logos also get `Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; sandbox`. A wrong hash → 404.
- Phone page budget: page + `audience.css` + `audience.js` + theme CSS < 50 KB (logo not counted); theme CSS < 2 KB.
- UI text: English or Traditional Chinese (Taiwan) only, never Simplified. Shared docs and English samples are English only; Chinese only in `.zh-TW` samples and `site/zh-tw/`. No money amounts in docs. No icons/emoji in our UI.
- Commit after each task with a plain-words subject (it becomes a changelog line), ending with the `Co-Authored-By` line. Never push.

## Review Focus

1. Unquoted color in YAML (`accent: #8a6d3b` is a YAML comment → value `None`): the error must say to quote the color, e.g. `theme: accent must be a quoted hex color like "#2c5ea8"`. Test in Task 1.
2. `theme:` present but empty, or only `logo:`: loads with no errors/warnings, colors stay default, logo still served. Tests in Tasks 1 and 2.
3. Uppercase hex and 3-digit hex (`"#8A6D3B"`, `"#fff"`) are accepted and normalized to lowercase 6-digit. Test in Task 1.
4. Logo given as an absolute path or with `../`: allowed (it is the presenter's own file); resolved against the question file's folder when relative. Test in Task 1.
5. A stale hash (`/theme.<old>.css`) after a restart with a changed theme returns 404, never the old content. Test in Task 2.

---

### Task 1: `theme.py` — parse, check, derive tokens

**Files:**
- Create: `src/simple_ars/theme.py`
- Modify: `src/simple_ars/questions.py` (add `"theme"` to `TOP_KEYS`; `QuestionFile.theme: Theme | None = None`; `parse_questions(text, base_dir: Path | None = None)`; `load_questions` passes `Path(path).parent`)
- Test: `tests/test_theme.py`, `tests/test_cli.py` (one new test)

**Interfaces:**
- Produces:
  - `THEME_KEYS = {"accent", "background", "text", "font", "logo"}`
  - `FONTS = {"sans": None, "serif": "<stack>", "rounded": "<stack>"}`
  - `@dataclass(frozen=True) class Theme: accent: str | None; background: str | None; text: str | None; font: str = "sans"; logo: Path | None = None` (colors normalized `#rrggbb` lowercase; `logo` absolute)
  - `parse_theme(raw: object, base_dir: Path | None, has_quiz: bool) -> tuple[Theme | None, list[str], list[str]]` → (theme, errors, warnings). `None`/`{}` → `(None, [], [])`. With `base_dir=None`, logo existence/size are not checked (only extension).
  - `contrast(a: str, b: str) -> float`
  - `theme_css(theme: Theme) -> str` — one `:root{...}` block setting the presenter tokens (`--surface-*`, `--border-*`, `--text-*`, `--blue-300/400/600`, `--on-accent`, `--font-sans`) and the phone tokens (`--bg --card --raised --line --strong --text --body --sec --muted --blue --blue-hi --blue-lo --on-accent --font`), emitting only the groups the theme sets (colors not set → those tokens omitted; `font: sans` → font vars omitted).
  - `QuestionFile.theme`

- [ ] **Step 1: Write failing tests** in `tests/test_theme.py`:
  - `test_no_theme_and_empty_theme_load_clean`: a file without `theme:` and one with `theme: {}` both give `qf.theme is None` and no warnings.
  - `test_colors_normalized`: `accent: "#8A6D3B"`, `background: "#fff"` → `"#8a6d3b"`, `"#ffffff"`.
  - `test_unquoted_color_error_says_quote`: `accent: #8a6d3b` (unquoted) → `QuestionFileError` whose message contains `quoted hex color`.
  - `test_bad_color_and_bad_font_are_errors`: `accent: "blue"`, `font: comic` → two errors.
  - `test_logo_checks(tmp_path)`: missing file → error; `.gif` → error; 1_048_577-byte png → error; 204_801-byte png → warning containing `aim for under 200 KB`; relative `logos/x.svg` resolves against the file's folder; absolute path accepted.
  - `test_unknown_theme_key_warns`: `theme: {colour: "#000"}` → warning `theme: unknown key 'colour' ignored`.
  - `test_contrast_known_values`: `contrast("#000000", "#ffffff") == pytest.approx(21.0, abs=0.01)`; `contrast("#777777", "#ffffff") == pytest.approx(4.48, abs=0.01)`.
  - `test_color_warnings`: background `#ffffff` + text `#bbbbbb` → warning starting `theme: text on background is 1.9:1`; accent `#dddddd` on white → `bars and buttons fade`; accent `#2f7d60` in a file with `answer:` → `correct-answer green`, but no such warning without `answer:`; accent `#b04e2c` with `answer:` → `error red`; background `#202020` → `dark backgrounds are not fully supported`; a good theme (accent `#1f3a8a`, background `#f8fafc`) → no warnings.
  - `test_missing_text_and_on_accent_pick_better_contrast`: background `#202020` → derived text `#f7f6f3`; accent `#f0d49e` → `--on-accent: #111111` in `theme_css`.
  - `test_default_colors_reproduce_todays_tokens`: `theme_css(Theme(accent="#2c5ea8", background="#f7f6f3", text="#111111"))` gives every token within 6/255 per RGB channel of today's values in `static/app.css` and `static/audience.css` `:root` (parse those files in the test).
  - `test_font_stacks`: `font: serif` → css contains `--font-sans:` and `--font:` with `Georgia`; `font: sans` → neither var present.
  - `test_theme_css_small`: a full theme's css is under 2048 bytes.
  - In `tests/test_cli.py`: `test_check_prints_theme_warnings`: `--check` on a file with low-contrast text exits 0 and prints a `  warning: theme: text on background` line.
- [ ] **Step 2:** Run `uv run pytest tests/test_theme.py tests/test_cli.py -q`. Expected: failures (module missing).
- [ ] **Step 3: Implement** `theme.py` and the `questions.py` wiring. Theme errors/warnings join the file's existing error/warning lists (errors raise `QuestionFileError` as today). Derive surfaces/hairlines/secondary text by linear RGB mixing of `background` toward `text` at fixed ratios, and blue-300/600 by mixing the accent toward white/black; pick the ratios so the default-colors test passes. HSL hue/lightness via `colorsys`.
- [ ] **Step 4:** Run `uv run pytest -q`. Expected: all pass (existing samples and skill tests unchanged).
- [ ] **Step 5: Commit** `New: a theme: block in the question file sets colors, a font style and a logo; --check warns about hard-to-read colors`.

### Task 2: Serve the theme

**Files:**
- Modify: `src/simple_ars/app.py`
- Test: `tests/test_api.py` (new tests; reuse its app/engine fixtures)

**Interfaces:**
- Consumes: `QuestionFile.theme`, `theme_css(theme)`.
- Produces: `theme_css` returns `""` when the theme sets no color and `font` is `sans`; routes `GET /theme.{h}.css` and `GET /theme/logo.{h}{ext}`; pages `/`, `/q/{token}`, `/present` get, only when a theme is set, `<link rel="stylesheet" href="/theme.<h>.css">` right after their existing stylesheet link and, only when a logo is set, `<meta name="ars-logo" content="/theme/logo.<h><ext>">` in `<head>`. `h` = first 10 hex chars of sha256 of the bytes served. Computed once in `create_app`.

- [ ] **Step 1: Write failing tests:**
  - `test_pages_unchanged_without_theme`: for `/`, `/q/<token>`, `/present?key=…`, the response body equals the static file's bytes.
  - `test_theme_link_and_logo_meta`: with a theme and an SVG logo, all three pages contain the link and the meta; the link's URL returns `text/css` with `immutable` in Cache-Control and the css text; the logo URL returns `image/svg+xml` with the CSP and `nosniff` headers.
  - `test_logo_only_theme`: theme with only a logo → pages have the meta and **no** css link (the link is inserted only when `theme_css` is non-empty).
  - `test_stale_hash_404`: `/theme.0000000000.css` and `/theme/logo.0000000000.svg` → 404; with no theme, any `/theme.*` → 404.
  - `test_phone_budget_with_theme`: bytes of `audience.html` (served) + `audience.css` + `audience.js` + theme css < 51_200.
- [ ] **Step 2:** Run them; expect failures.
- [ ] **Step 3: Implement** in `app.py`. Pages keep `NO_STORE`. Without a theme keep using `FileResponse` exactly as today.
- [ ] **Step 4:** `uv run pytest -q` passes.
- [ ] **Step 5: Commit** `The app serves the theme's colors and logo once per phone, cached for the whole talk`.

### Task 3: Show the theme on both screens

**Files:**
- Modify: `src/simple_ars/static/audience.css` (add `--on-accent: #ffffff` and `--font: <today's stack>` to `:root`; body uses `var(--font)`; the literal `#fff` button text → `var(--on-accent)`; `.logo` rule), `audience.js`, `landing.js` (insert `<img class="logo" alt="">` as the first child of `main` when `meta[name=ars-logo]` exists), `app.css` (`.logo-title`, `.logo-corner` rules), `present.js` (title page: logo above the title; every other screen: small logo in a corner nothing else uses — check all states: idle, voting, stopped, cloud, answers panel, fastest podium, scoreboard, lobby name wall)
- Test: `tests/test_api.py` (`test_audience_css_uses_on_accent_var`: no literal `#fff` color for button text left in `audience.css`), visual check with Playwright

- [ ] **Step 1:** Write the css test; run; expect failure.
- [ ] **Step 2:** Implement. Sizes from Global Constraints. No logo meta → no element added, no space reserved.
- [ ] **Step 3: Visual check.** Write a throwaway script in the scratchpad (not committed) that starts the app with `--no-tunnel --no-browser` on `questions/sample-party.yaml` after Task 4, or on a temp themed file now, and screenshots presenter (title, a voting choice, stopped with results, scoreboard) and phone (landing, a question) at 390×800. Confirm: logo sizes, nothing overlapped, QR still black on white, text readable. Also run once with no theme and compare with `git stash` screenshots: identical.
- [ ] **Step 4:** `uv run pytest -q` passes.
- [ ] **Step 5: Commit** `Presenter screen and phones show the theme's colors, font style and logo`.

### Task 4: Themed samples

**Files:**
- Modify: `questions/sample-party.yaml`, `questions/sample-party.zh-TW.yaml` (warm wedding theme, `font: serif`, `logo: logos/sample-party.svg` / `logos/sample-party.zh-TW.svg`), `questions/sample-quiz.yaml`, `questions/sample-quiz.zh-TW.yaml` (navy/indigo accent, white or cool-white background, `font: rounded`, no logo). Talk samples unchanged. Short comment lines explaining `theme:` (English in English files, Traditional Chinese in zh-TW files).
- Create: `questions/logos/sample-party.svg` ("A&B" monogram), `questions/logos/sample-party.zh-TW.svg` ("安&哲" monogram), each under 5 KB, no script, no external references (text as paths or a system font with a generic fallback).
- Modify: `.gitignore` (add `questions/logos/*`, `!questions/logos/sample-party.svg`, `!questions/logos/sample-party.zh-TW.svg`), `tools/pack_skill.py` (pack the two logos as `make-ars-questions/examples/logos/<name>`; exit 1 if missing)
- Test: existing sample tests (load with no warnings, both languages), `tests/test_pack_skill.py` (`test_zip_contains_sample_logos`), new `test_theme_samples` in `tests/test_theme.py`: party samples have a theme with a logo that exists; quiz samples have a theme without a logo; talk samples have no theme; all six load with **no warnings**.

- [ ] **Step 1:** Write the tests; run; expect failures.
- [ ] **Step 2:** Edit samples, add logos, `.gitignore`, pack script. Pick colors that give no warnings.
- [ ] **Step 3:** `uv run pytest -q` passes; `uv run simple-ars --check questions/sample-party.yaml` prints `OK` with no warning lines (same for the other five).
- [ ] **Step 4: Commit** `Samples: the party game and quiz samples show their own themes; the wedding sample has a logo`.

### Task 5: The skill proposes themes

**Files:**
- Modify: `.claude/skills/make-ars-questions/SKILL.md` (one optional step after the questions are agreed, before the save summary: "Do you want your own look (colors, a font style, a logo), or the default?"; from a description, brand color or logo; summary line format `Accent: deep green #2f5d50 · Background: warm white #faf7f2 · Font: serif · Logo: logos/acme.png`; propose only light backgrounds and themes that give no `--check` warnings; fix colors if `--check` warns; if the presenter insists on other colors, explain once, then write them; copy the presenter's logo into `questions/logos/` without overwriting in Claude Code/Cowork, tell them where to put it in chat; "use the theme from my last talk" copies the block)
- Modify: `.claude/skills/make-ars-questions/rules.md` (a `theme` section: every key, allowed values, the error limits, the warning rules with the same thresholds, a complete example, and `# wrong:` examples: unquoted color, unknown font)
- Modify: `tests/test_make_ars_questions_skill.py` (keys check covers `THEME_KEYS`; `rules.md` states `4.5:1`, `3:1`, `1 MB`, `200 KB`)

- [ ] **Step 1:** Extend the tests; run; expect failures.
- [ ] **Step 2:** Edit the skill files (English only, no CJK characters in them).
- [ ] **Step 3:** `uv run pytest -q` passes; `uv run python tools/pack_skill.py` succeeds.
- [ ] **Step 4: Commit** `Skill: /make-ars-questions can pick a theme (colors, font style, logo) that reads well`.

### Task 6: Docs and website

**Files:**
- Modify: `README.md` (section "Your own look" after "Question file": 5–8 lines, the YAML example, "ask Claude to pick it", that colors only warn), `docs/user-manual.md` §2 (full reference: keys, values, errors, warnings, logo sizes, where the logo shows), `docs/decisions.md` (Q36: theme in the question file, colors/font style/logo only, the tool warns and never stops on colors, Course Deck stays the default; Q30 unchanged), `docs/design-plan.md` §11 (one paragraph: themes override the tokens; fixed colors), `CHANGELOG.md` (Unreleased line), `CLAUDE.md` (status sentence)
- Modify: `site/index.html`, `site/zh-tw/index.html` (section `id="theme"`, "Your own look" / 「自訂外觀」, after the skill section; one themed presenter screenshot and one themed phone screenshot; one line in the skill section that it can also pick the look; nav unchanged)
- Modify: `tools/site/screens.py` + create `tools/site/demo.theme.en.yaml`, `tools/site/demo.theme.zh-TW.yaml` (choice questions only, a theme with a logo); output `site/img/<en|zh-TW>/theme-present.png` and `theme-phone.png`. Run it outside the sandbox if it needs network.

- [ ] **Step 1:** Write docs and site sections.
- [ ] **Step 2:** Generate the screenshots; look at them.
- [ ] **Step 3:** `uv run pytest -q` passes; open both site pages in Playwright at 1300 px and 390 px and check the new section's layout.
- [ ] **Step 4: Commit** `README, manual and website: how to give the screens your own colors, font style and logo`.
