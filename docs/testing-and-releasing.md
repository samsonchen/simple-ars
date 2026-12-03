# Testing and releasing

For people changing simple_ars. To use it, see [user-manual.md](user-manual.md).

## 1. Tests

Setup once: `uv sync` (installs pytest and httpx with the app).

### Unit and API tests

```bash
uv run pytest                                   # all tests, a few seconds
uv run pytest tests/test_state.py::test_name    # one test
```

No network needed. AI calls use a fake runner; the tunnel tests use a fake `cloudflared`.

### Phone page recovery check

```bash
uv run --with playwright python tools/phone_recovery_check.py
```

Runs the app on `127.0.0.1:8797` (no tunnel, no AI) and opens the phone page in a headless browser. It fakes a Cloudflare 429, a request that stalls past the 10-second timeout, a vote whose response is lost, and failing polls. It passes when every answer still arrives without anyone tapping again, and nothing is counted twice. Takes about a minute; exits with an error if any check fails.

First time only, install the browser: `uv run --with playwright playwright install chromium`.

Run it after any change to `src/simple_ars/static/audience.js`.

### Load test

Not written yet (milestone M5): 100 simulated phones through the public URL, pass = 0 errors and p95 under 500 ms. Until then, nobody has measured the real ceiling.

### By hand, before a talk

- Start with `--no-tunnel` and vote from your own phone on the same Wi-Fi.
- Start with the Quick Tunnel and vote from your phone on mobile data.
- Press Ctrl-C mid-vote, run the same command again, press Enter at the resume question, and check the votes are still there.
- The full pre-talk checklist is in [user-manual.md §8](user-manual.md#8-before-every-talk).

### Running tests from Claude Code

Claude Code's Bash sandbox blocks `cloudflared` from reaching `api.trycloudflare.com`, and real `claude -p` calls need network too. Run tunnel and live-AI tests with the sandbox disabled. The unit tests and the phone recovery check work inside it.

### Website screenshots

```bash
uv run --with playwright python tools/site/screens.py
```

Takes the screenshots in `site/img/<en|zh-TW>/` from the real app, using `tools/site/demo.*.yaml`. It calls `claude -p`, so it needs network. Re-run it after UI changes. The website deploys by itself on every push to `main` (`.github/workflows/pages.yml`); it is not tied to releases.

## 2. Changelog

[CHANGELOG.md](../CHANGELOG.md) is for people running simple_ars. The release script writes each version's section from git history:

- **`### Commits`**: the subject line of every commit since the last `Release X.Y.Z` commit, oldest first, with its short hash. Merges and release commits are left out.
- **Hand-written notes** under `## Unreleased`, if any, go above that list. Use them for what a list of commits doesn't say well: the main new features, or something people must do differently.

Because commit subjects end up in the changelog, write them so people running simple_ars understand them: "Phone page recovers by itself from temporary failures", not "fix submit() 429 handling".

## 3. Releasing

Versions are `MAJOR.MINOR.PATCH`, kept in `pyproject.toml`:

- **patch** (0.2.0 → 0.2.1): fixes only.
- **minor** (0.2.1 → 0.3.0): something new, or a change in behavior.
- **major**: not before 1.0.

Steps:

1. Optional: write notes under `## Unreleased` in `CHANGELOG.md`.
2. `uv run pytest` (and the phone recovery check if the phone page changed).
3. `uv run python tools/release.py minor --dry-run` to see the new version and its changelog section.
4. `uv run python tools/release.py minor` (or `patch` / `major`). It shows the section again and asks `Commit and push? [y/N]`; `--yes` skips the question.

The script stops, changing nothing, unless:

- you are on `main`,
- only `CHANGELOG.md` has uncommitted edits,
- there are commits since the last release, or notes under `## Unreleased`,
- the new version is not already in the changelog,
- it knows where the release starts: the last `Release X.Y.Z` commit. Before the first release made by the script there is none, so give the last commit of the previous version: `--since <commit>` (for 0.2.0: `--since 7ead28b`, the end of 0.1.0).

Then it:

1. sets the new version in `pyproject.toml` and `uv.lock` (via `uv lock`),
2. renames `## Unreleased` to `## <version> — <today>`, adds the `### Commits` list, and puts an empty `## Unreleased` above it,
3. commits `Release <version>`,
4. pushes `main` as its last step: the release commit and every earlier commit not yet on GitHub. Before asking, it lists those commits; after pushing, it checks none is left behind.

It does not make git tags.
