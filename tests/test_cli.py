"""Command-line details: version label."""


def test_version_label_reads_release_date_from_changelog(tmp_path):
    from importlib.metadata import version

    from simple_ars.__main__ import version_label
    v = version("simple-ars")
    log = tmp_path / "CHANGELOG.md"
    log.write_text(f"# Changelog\n\n## Unreleased\n\n## {v} — 2026-12-03\n\n- x\n", encoding="utf-8")
    assert version_label(log) == f"{v} (2026-12-03)"
    log.write_text("# Changelog\n\n## 9.9.9 — 2030-01-01\n", encoding="utf-8")
    assert version_label(log) == v  # no section for this version: version only
    assert version_label(tmp_path / "missing.md") == v
