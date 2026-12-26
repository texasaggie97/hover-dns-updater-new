"""Tests that the pinned Python and Poetry versions agree across files."""

import re
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent


def _matches(pattern, relative_path):
    text = (REPOSITORY_ROOT / relative_path).read_text()
    return re.findall(pattern, text, flags=re.MULTILINE)


def test_python_minor_version_is_consistent():
    dockerfile_versions = set(
        _matches(r"^FROM python:(\d+\.\d+)-slim\b", "Dockerfile")
    )
    assert len(dockerfile_versions) == 1, (
        "expected one python:X.Y-slim base image in Dockerfile, "
        f"found {sorted(dockerfile_versions)}"
    )
    expected = dockerfile_versions.pop()

    docker_version_checks = {
        f"{major}.{minor}"
        for major, minor in _matches(
            r"sys\.version_info\[:2\]\s*==\s*\((\d+),\s*(\d+)\)",
            ".github/workflows/test-docker.yml",
        )
    }
    declared = {
        "pyproject.toml": set(
            _matches(r'^python = "\^(\d+\.\d+)"', "pyproject.toml")
        ),
        ".github/workflows/test-package.yml": set(
            _matches(
                r'python-version: \["(\d+\.\d+)"\]',
                ".github/workflows/test-package.yml",
            )
        ),
        ".github/workflows/test-docker.yml": docker_version_checks,
        "INSTALL.sh": set(_matches(r"\bpython(\d+\.\d+)\b", "INSTALL.sh")),
        "hover-dns-updater.service": set(
            _matches(r"\bpython(\d+\.\d+)\b", "hover-dns-updater.service")
        ),
        "tests/test_installer.py": set(
            _matches(r"\bpython(\d+\.\d+)\b", "tests/test_installer.py")
        ),
    }

    mismatches = {
        path: sorted(versions)
        for path, versions in declared.items()
        if versions != {expected}
    }
    assert not mismatches, (
        f"Python version mismatch: Dockerfile uses {expected}; "
        f"files that differ: {mismatches}"
    )


def test_poetry_version_is_consistent():
    dockerfile_versions = set(_matches(r"POETRY_VERSION=([\d.]+)", "Dockerfile"))
    workflow_versions = set(
        _matches(r"poetry-version:\s*([\d.]+)", ".github/workflows/test-package.yml")
    )
    assert dockerfile_versions, "Dockerfile does not pin POETRY_VERSION"
    assert dockerfile_versions == workflow_versions, (
        "Poetry version mismatch: Dockerfile has "
        f"{sorted(dockerfile_versions)}, test-package.yml has "
        f"{sorted(workflow_versions)}"
    )
