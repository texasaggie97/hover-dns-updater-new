"""Tests for the release notes script."""

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts/generate-release-notes.py"


def load_script():
    spec = importlib.util.spec_from_file_location("generate_release_notes", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


notes = load_script()


def test_excerpt_strips_comments_and_limits_lines():
    body = (
        "<!-- rebase-check -->\n\nIntro line\n"
        + "\n".join(f"line {i}" for i in range(1, 15))
        + "\n"
    )
    lines, truncated = notes.excerpt(body)
    assert len(lines) == 10
    assert lines[0] == "Intro line"
    assert lines[-1] == "line 9"
    assert truncated is True


def test_excerpt_without_body_is_empty():
    assert notes.excerpt("") == ([], False)
    assert notes.excerpt(None) == ([], False)


def test_renovate_item_has_title_and_link_only():
    item = notes.pull_request_item(
        {
            "title": "Update docker/setup-qemu-action action to v4",
            "body": "lots of notes\nline 2",
            "html_url": "https://github.com/o/r/pull/43",
            "user": {"login": "renovate[bot]"},
            "head": {"ref": "renovate/x"},
        }
    )
    assert item["excerpt"] == []
    text = notes.render_notes("v2.0.2", "v2.0.1", [item])
    assert (
        "- Update docker/setup-qemu-action action to v4\n  https://github.com/o/r/pull/43"
        in text
    )
    assert "lots of notes" not in text


def test_other_item_includes_description_excerpt():
    body = "\n".join(
        ["Fixes the retry loop.", "", "Second paragraph line."]
        + [f"More {i}" for i in range(12)]
    )
    item = notes.pull_request_item(
        {
            "title": "Add retry backoff",
            "body": body,
            "html_url": "https://github.com/o/r/pull/45",
            "user": {"login": "texasaggie97"},
            "head": {"ref": "feature/retry"},
        }
    )
    text = notes.render_notes("v2.0.2", "v2.0.1", [item])
    assert "- Add retry backoff" in text
    assert "  Fixes the retry loop." in text
    assert "  Second paragraph line." in text
    assert "  …" in text
    assert "  https://github.com/o/r/pull/45" in text


def test_readme_release_pull_request_is_excluded():
    assert notes.is_readme_release_pr(
        {
            "title": "Update README versions for v2.0.2",
            "head": {"ref": "release/readme-v2.0.2"},
        }
    )
    assert notes.is_readme_release_pr(
        {"title": "x", "head": {"ref": "release/readme-v2.0.2"}}
    )
    assert not notes.is_readme_release_pr(
        {"title": "Other", "head": {"ref": "feature/x"}}
    )


def test_render_notes_without_previous_tag():
    text = notes.render_notes("v2.0.2", "", [])
    assert text.startswith("v2.0.2\n\nChanges:\n")
    assert "- No pull requests recorded." in text


def test_commit_item_uses_first_message_line():
    item = notes.commit_item(
        {
            "sha": "abc",
            "html_url": "https://github.com/o/r/commit/abc",
            "commit": {"message": "Fix retry\n\nBody text"},
        }
    )
    assert item["title"] == "Fix retry"
    assert item["url"] == "https://github.com/o/r/commit/abc"
    assert item["excerpt"] == []
