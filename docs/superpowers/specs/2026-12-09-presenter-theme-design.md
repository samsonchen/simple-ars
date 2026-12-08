# Presenter theme: colors, font and logo — design

Status: draft for Samson's review, 2026-12-09 (builder check done).

## Why

Presenters want the screens to look like their event: a company's colors, a wedding's colors, a school logo. Samson wants only basic visual flexibility (colors, font, logo) that can't break the layout or the user experience, kept small and simple. Presenters should get their theme from Claude (the `/make-ars-questions` skill), not write it by hand.

## Goals

- An optional `theme:` block in the question file sets an accent color, a background color, a text color, a font style and a logo.
- The theme applies to the presenter screen (all states, title page included) and to the phone pages (landing, name entry, question pages).
- The layout stays ours. A theme only changes color values, the font stack and one logo image, so every theme works on a projector and on a narrow phone.
- Loading stays fast: the logo and the theme CSS are downloaded once per phone per talk, not on every question change.
- `--check` and startup validate the form of the theme (valid hex colors, known font, logo file present and not too big). Color choices only ever give **warnings**, never errors (Samson, 2026-12-09): a presenter who writes colors by hand gets exactly what they wrote, dark backgrounds included, plus a warning when the colors are hard to read. The skill picks colors that give no warnings.
- The `/make-ars-questions` skill offers a theme as one optional step at the end, from a plain description ("our company blue", "sage and gold for the wedding", "match this logo").
- Samples show themes. README, manual and website mention themes briefly.

## Non-goals

- Custom CSS, HTML templates or layout changes from the presenter.
- Background images or patterns.
- Uploaded font files. (See "Fonts" below for why.)
- Theming the PDF report, the CSV files or the website.
- A separate theme file (option B from the discussion). Samson picked option A: the theme lives inside the question file. A separate file can be added later without breaking A.
- Changing the theme while the app runs. The file is read at startup, as now (hot reload is not built).

## Anti-goals (a failure even if it works)

- A theme can hide the vote buttons, the QR code or the session code, or change the layout. (Colors that read badly are possible with hand-written themes, by Samson's choice; the skill never produces them.)
- The phone page grows past its budget (<50 KB, one CSS + one JS module, system fonts) or reloads a big file on every question.
- A file without `theme:` looks or behaves any differently from today.
- An SVG logo can run script.

## Approaches considered

- **A. `theme:` block inside the question file** (picked by Samson). One file per talk. Reusing a look means copying the block, which the skill can do ("use the theme from my last talk").
- **B. Separate theme file** (`theme: themes/acme.yaml`). Better for one brand across many talks, but a second file to keep and explain. Not built now.
- **Raw presenter CSS/HTML** was rejected early: one bad rule can hide the vote buttons, and our class names would become a public interface.

## The file format

```yaml
theme:
  accent: "#8a6d3b"        # bars, buttons, live markers, highlights
  background: "#fbf8f3"    # page background
  text: "#2b2420"          # optional; titles and body text
  font: serif              # optional; sans (default) | serif | rounded
  logo: logos/amy-ben.svg  # optional; PNG, JPEG, WebP or SVG, relative to this file
```

Rules:

- Every key in `theme:` is optional, and `theme:` itself is optional. Unknown keys inside `theme:` give a warning and are ignored (same as unknown top-level keys today).
- Colors are `#rgb` or `#rrggbb` hex strings, in quotes. Anything else is an error. (Color names are not accepted: one form is easier to check and to explain.)
- If `text` is missing, it is near-black or near-white, whichever reads better on `background`.
- If `background` is missing, it stays the default (`#f7f6f3`).
- If `accent` is missing, it stays the default blue (`#2c5ea8`).
- `font` is one of `sans`, `serif`, `rounded`. Anything else is an error.
- `logo` is a path relative to the question file's folder. The file must exist and end in `.png`, `.jpg`, `.jpeg`, `.webp` or `.svg`.

### Checks (`--check` and startup use the same loader)

The tool checks form, never taste. Errors (the app does not start, exit 2):

- a color that is not `#rgb`/`#rrggbb`
- `font` not in the list
- `logo` missing, not a file, wrong extension, or over 1 MB

Warnings (the app starts):

- `logo` over 200 KB ("phones download it once; smaller loads faster")
- unknown keys inside `theme:`
- color warnings (Samson, 2026-12-09: the tool checks color schemes but never stops for them). A plain program, no AI: WCAG relative luminance and contrast ratio, plus a hue comparison. Each warning names the pair, the ratio and the target, e.g. `theme: text on background is 2.1:1, hard to read (aim for 4.5:1)`:
  - `text` on `background` below 4.5:1
  - `accent` on `background` below 3:1 (bars and buttons fade)
  - button text (white or near-black, whichever is better) on `accent` below 4.5:1
  - in files with any `answer:`, `accent` close to the correct green `#2f7d60` or the error terracotta `#b04e2c` (hue within 30° and similar lightness; the builder fixes the exact test in code)
  - `background` dark (relative luminance below a threshold the builder sets): "dark backgrounds are not fully supported; some parts stay light"

The checks live in one small module that the skill's rules mirror (same thresholds).


## How the theme is applied

### Colors

The server turns the three colors into the full token set both screens already use (presenter `app.css` tokens such as `--surface-slide`, `--surface-card`, `--border-hairline`, `--text-*`, `--blue-*`; phone `audience.css` tokens `--bg`, `--card`, `--line`, `--text`, `--blue*` …). The derivation runs in Python, not CSS `color-mix()`, so older phones get the same result.

- Surfaces, hairlines and secondary/muted text are mixes of `background` and `text` at fixed ratios chosen to match today's default palette. Rule of thumb: with the default colors as input, the derived tokens must equal (or be within a hair of) today's values.
- The three blue tokens (`-300`, `-400`, `-600`) become the accent lightened/darkened. `--on-accent` (text on accent buttons) is white or near-black, whichever has more contrast.
- Fixed meaning colors stay fixed: correct green, terracotta for errors and banners, amber warnings. A dark `background` is accepted and the derived tokens follow it (surfaces and text work out from `background` and `text`), but colors that are hard-coded in the CSS/JS today (for example white button text, white cards) are not audited for dark themes. A hand-made dark theme may look odd in places; that is accepted.
- The QR code stays black on white in its own white box, whatever the theme, so every phone camera can read it.

The server serves this as a small stylesheet, `/theme.css`, that only redefines `:root` variables (one block for the presenter tokens, one for the phone tokens; both pages may load the same file).

### Font

`font` picks a system font stack. No font files are shipped or downloaded.

| `font` | stack (Latin first, then Traditional Chinese) |
|---|---|
| `sans` (default) | today's stacks, unchanged |
| `serif` | `"Iowan Old Style", "Palatino Linotype", Georgia, "Songti TC", "Noto Serif TC", PMingLiU, serif` |
| `rounded` | `ui-rounded, "SF Pro Rounded", "Arial Rounded MT Bold", "Yuanti TC", "PingFang TC", "Noto Sans TC", sans-serif` |

The builder may adjust the exact stacks; each must end in a generic family and include a Traditional Chinese font.

Why no font files: a Chinese font is several MB, which breaks the phone page budget, and the presenter screen alone gains little from a font the audience never sees on their phones. Named stacks cover the common wishes (formal, friendly).

### Logo

- Served at `/theme/logo.<hash>.<ext>`, where the hash is a short content hash. Response headers: `Cache-Control: public, max-age=31536000, immutable`, correct `Content-Type`, `X-Content-Type-Options: nosniff`. SVG responses also carry `Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; sandbox`, and the pages show the logo only with `<img>` (which never runs SVG scripts).
- `/theme.css` is served the same way (`/theme.<hash>.css`, immutable), or inlined; builder's call.
- Pages get the theme link without a flash of the default look: the app already serves the pages through its own routes (`/`, `/q/{token}`, `/join`, `/present`), so it inserts the `<link>` (and the logo URL) into the HTML it returns. With no theme, nothing is inserted and the pages are byte-for-byte what they are today.
- Where the logo appears:
  - Presenter title page: above the title, at most 120 px tall.
  - Presenter question screens: a small logo, at most 40 px tall, in a corner that nothing else uses (builder picks it and checks every state: idle, voting, stopped, cloud, answers panel, podium, scoreboard).
  - Phones: centered at the top of the landing, name entry and question pages, at most 36 px tall, above the title.
  - Wide logos are capped by width too (presenter 360 px / 160 px, phone 60% of the column). `alt` is empty (decorative).

### Budget

- `theme.css` is under 2 KB.
- The phone page with a theme: page + `audience.css` + `audience.js` + `theme.css` stays under 50 KB, not counting the logo. The logo is downloaded once per phone per talk because of the immutable URL.

## The skill (`/make-ars-questions`)

- After the questions are agreed (before the save summary), ask once: "Do you want your own look (colors, a font style, a logo), or the default?" Default is fine and quick.
- From a description ("our company blue", "sage and gold"), a brand color, or a logo the presenter gives (in Claude Code it can read the image), the skill picks `accent`, `background`, optional `text`, and `font`, and shows them in the summary in plain words with the hex codes ("Accent: deep green #2f5d50 · Background: warm white #faf7f2 · Font: serif · Logo: logos/acme.png").
- The skill proposes only themes that give no color warnings. It always proposes a light background and follows the same rules as the tool's warnings (written in `rules.md`, with WCAG contrast):
  - `text` on `background` at least 4.5:1;
  - `accent` on `background` at least 3:1;
  - button text (white or near-black) on `accent` at least 4.5:1;
  - in files with any `answer:`, an accent clearly different from the correct green `#2f7d60` and the error terracotta `#b04e2c` (hue at least 30° away).
  Where it can run `simple-ars --check`, the warnings tell it; in chat it uses the same formula by hand and stays with safe, clearly light backgrounds and dark accents. If the presenter insists on colors that break these rules, it says why once, then writes what they asked.
- Logos: in Claude Code / Cowork with the folder open, it copies the presenter's logo into `questions/logos/` (never overwriting) and refers to it as `logos/<name>`. In chat apps it tells the presenter where to put the logo file.
- "Use the theme from my last talk" copies the `theme:` block from that file.
- `rules.md` documents every `theme` key, the allowed values and limits, with a complete example and `# wrong:` examples; the existing skill tests (every key mentioned, examples load, `# wrong:` blocks fail with the listed number of errors) cover the new keys. `tools/pack_skill.py` also packs the sample logos so the zip's examples load.

## Samples (builder's call, see "Calls made" below)

- `questions/sample-party.yaml` and `.zh-TW.yaml`: a warm wedding theme (for example accent dusty rose or gold, warm white background, `font: serif`) and a small SVG monogram logo in `questions/logos/` (text-free shapes, or initials "A&B" in the English file and "安&哲" in the zh-TW file).
- `questions/sample-quiz.yaml` and `.zh-TW.yaml`: a training theme (deep navy or indigo accent, which passes the checks and is far from both correct-green and error-terracotta; white or cool-white background; `font: rounded`), no logo. Not red: a red accent would look like the "wrong" color.
- `questions/sample.yaml` and `.zh-TW.yaml` keep the default look, so the samples show the default too.
- `.gitignore` un-ignores the sample logos. Tests already parametrize over the six samples; they must load with no warnings.

## Docs

- README: a short "Your own look" section (5–8 lines, the YAML example, "ask Claude to pick it"), after "Question file".
- Manual: the full reference in §2 (keys, values, checks).
- Website (EN and zh-TW): a short section "Your own look" / 「自訂外觀」 after the skill section, with one themed presenter screenshot and one themed phone screenshot from `tools/site/screens.py` (a themed demo file), plus a one-line mention in the skill section. Not added to "What it's for" (eight cards stay eight).
- decisions.md: new Q36 recording this design (does not change Q30: Course Deck stays the default look).
- design-plan §11 notes the theme overrides; CHANGELOG Unreleased line; CLAUDE.md status sentence.

## Calls made (Claude's, for Samson to check)

1. Font is a choice of three system font stacks, not an uploaded font file (Chinese fonts are several MB).
2. Colors only as `#hex`; three inputs, everything else derived.
3. Correct-green, error and warning colors and the QR box stay fixed.
4. Themes go into the existing party and quiz samples (two themes plus the default talk sample), instead of new sample files, keeping one sample per use.
5. Logo limits: error over 1 MB, warning over 200 KB.
6. Color rules (Samson: the tool warns, never stops): text 4.5:1, accent 3:1, button text 4.5:1, accent away from correct-green and error-terracotta in quiz/party files, a warning for dark backgrounds. The skill avoids every warning.
7. With `--resume`, the theme comes from the question file as read at that startup (it is not stored in the run).
8. Pages without a theme keep today's plain file responses; the HTML is rewritten only when a theme is set.

## Left to the builder

The exact color-mix ratios, the green-closeness test, the exact font stacks, the presenter logo corner, how `/theme.css` is delivered (separate immutable file or inline), the sample colors and logo art, and the themed demo for site screenshots.
