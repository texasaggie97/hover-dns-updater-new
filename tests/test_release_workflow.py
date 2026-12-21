"""Tests for tag release metadata and README updates."""

import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github/workflows/release.yml"
UPDATE_README = ROOT / "scripts/update-release-readme.py"


@pytest.mark.parametrize(
    ("tag", "prerelease"),
    [
        ("v1.2.3", False),
        ("v1.2.4-rc.1", True),
        ("v2.0.0-beta.2", True),
        ("v1.2.3-" + "a" * 121, True),
    ],
)
def test_release_metadata(tmp_path, tag, prerelease):
    workflow = WORKFLOW.read_text()
    script = (
        workflow.split("      - name: Determine release metadata\n", 1)[1]
        .split("        run: |\n", 1)[1]
        .split("\n      - name:", 1)[0]
    )
    output = tmp_path / "output"
    result = subprocess.run(
        ["bash", "-e", "-c", textwrap.dedent(script)],
        env={**os.environ, "GITHUB_REF_NAME": tag, "GITHUB_OUTPUT": str(output)},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert output.read_text().splitlines() == [
        f"tag={tag}",
        f"prerelease={str(prerelease).lower()}",
    ]


@pytest.mark.parametrize("tag", ["v", "v01.2.3", "v1.2.3-rc..1", "v1.2.3-" + "a" * 122])
def test_invalid_tags_fail_before_publication(tmp_path, tag):
    workflow = WORKFLOW.read_text()
    script = (
        workflow.split("      - name: Determine release metadata\n", 1)[1]
        .split("        run: |\n", 1)[1]
        .split("\n      - name:", 1)[0]
    )
    output = tmp_path / "output"
    result = subprocess.run(
        ["bash", "-e", "-c", textwrap.dedent(script)],
        env={**os.environ, "GITHUB_REF_NAME": tag, "GITHUB_OUTPUT": str(output)},
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert not output.exists()


def test_missing_docker_credentials_fail_before_publication():
    workflow = WORKFLOW.read_text()
    script = (
        workflow.split("      - name: Check Docker Hub credentials\n", 1)[1]
        .split("        run: |\n", 1)[1]
        .split("\n      - name:", 1)[0]
    )
    result = subprocess.run(
        ["bash", "-e", "-c", textwrap.dedent(script)],
        env={
            **os.environ,
            "DOCKERHUB_USERNAME": "",
            "DOCKERHUB_TOKEN": "",
        },
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "DOCKERHUB_USERNAME" in result.stdout
    assert "DOCKERHUB_TOKEN" in result.stdout


def test_missing_branch_token_fails_before_publication():
    workflow = WORKFLOW.read_text()
    script = (
        workflow.split("      - name: Check README update credentials\n", 1)[1]
        .split("        run: |\n", 1)[1]
        .split("\n      - name:", 1)[0]
    )
    result = subprocess.run(
        ["bash", "-e", "-c", textwrap.dedent(script)],
        env={**os.environ, "RELEASE_BRANCH_TOKEN": ""},
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "RELEASE_BRANCH_TOKEN" in result.stdout


@pytest.mark.parametrize(
    ("tag", "expected"),
    [
        ("v1.2.3", "v1.2.3"),
        ("v1.2.4-rc.1", "v1.0.1, v1.2.4-rc.1"),
        ("v1.0.1-rc.2", "v1.0.1"),
        ("v0.9.9-beta.1", "v1.0.1"),
    ],
)
def test_update_readme_for_release(tmp_path, tag, expected):
    readme = tmp_path / "README.md"
    readme.write_text("before\n| Versions | v1.0.1, v1.1.0-rc.1 |\nafter\n")
    result = subprocess.run(
        [sys.executable, str(UPDATE_README), tag, str(readme)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert readme.read_text() == f"before\n| Versions | {expected} |\nafter\n"


@pytest.mark.parametrize(
    "content",
    ["no row\n", "| Versions | invalid |\n", "| Versions | v1.0.1 |\n" * 2],
)
def test_update_readme_rejects_invalid_rows(tmp_path, content):
    readme = tmp_path / "README.md"
    readme.write_text(content)
    result = subprocess.run(
        [sys.executable, str(UPDATE_README), "v1.2.3", str(readme)],
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "exactly one valid Versions row" in result.stderr
    assert readme.read_text() == content
