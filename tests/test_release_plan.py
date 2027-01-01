"""Tests for the release plan script."""

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts/plan-release.py"


def load_script():
    spec = importlib.util.spec_from_file_location("plan_release", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


planner = load_script()


@pytest.mark.parametrize(
    ("tag", "expected"),
    [("v1.2.3", "v1.2.4"), ("v2.0.9", "v2.0.10"), ("v0.0.0", "v0.0.1")],
)
def test_next_patch_tag(tag, expected):
    assert planner.next_patch_tag(tag) == expected


@pytest.mark.parametrize("tag", ["", "v1.2", "1.2.3", "v1.2.3-rc.1"])
def test_next_patch_tag_rejects_unstable(tag):
    with pytest.raises(planner.ReleaseError):
        planner.next_patch_tag(tag)


@pytest.mark.parametrize("tag", ["v2.0.2", "v2.0.2-rc.1", "v1.2.3-" + "a" * 121])
def test_validate_tag_accepts(tag):
    assert planner.validate_tag(tag) == tag


@pytest.mark.parametrize(
    "tag", ["v", "v01.2.3", "v1.2.3-rc..1", "v1.2.3-" + "b" * 122, ""]
)
def test_validate_tag_rejects(tag):
    with pytest.raises(planner.ReleaseError):
        planner.validate_tag(tag)


def test_scheduled_plan_skips_prerelease():
    result = planner.scheduled_plan(
        {"tag_name": "v2.0.1-rc.1", "prerelease": True},
        {"ahead_by": 4},
        lambda tag: False,
    )
    assert result["skip"] == "true"
    assert "prerelease" in result["reason"]


def test_scheduled_plan_skips_without_unreleased_commits():
    result = planner.scheduled_plan(
        {"tag_name": "v2.0.1", "prerelease": False},
        {"ahead_by": 0},
        lambda tag: False,
    )
    assert result["skip"] == "true"


def test_scheduled_plan_skips_readme_only_changes():
    result = planner.scheduled_plan(
        {"tag_name": "v2.0.1", "prerelease": False},
        {"ahead_by": 1, "files": [{"filename": "README.md"}]},
        lambda tag: False,
    )
    assert result["skip"] == "true"
    assert "README.md" in result["reason"]


def test_scheduled_plan_tags_dependency_changes():
    result = planner.scheduled_plan(
        {"tag_name": "v2.0.1", "prerelease": False},
        {
            "ahead_by": 2,
            "files": [
                {"filename": "README.md"},
                {"filename": ".github/workflows/test-package.yml"},
            ],
        },
        lambda tag: False,
    )
    assert result["skip"] == "false"
    assert result["tag"] == "v2.0.2"
    assert result["previous_tag"] == "v2.0.1"
    assert result["branch"] == "release/readme-v2.0.2"


def test_scheduled_plan_refuses_existing_tag():
    with pytest.raises(planner.ReleaseError):
        planner.scheduled_plan(
            {"tag_name": "v2.0.1", "prerelease": False},
            {"ahead_by": 1, "files": [{"filename": "src/x.py"}]},
            lambda tag: True,
        )


def test_scheduled_plan_rejects_nonstable_latest():
    with pytest.raises(planner.ReleaseError):
        planner.scheduled_plan(
            {"tag_name": "0.1.0", "prerelease": False},
            {"ahead_by": 1},
            lambda tag: False,
        )


def test_manual_plan_uses_requested_tag():
    result = planner.manual_plan(
        "v3.0.0-rc.1", {"tag_name": "v2.0.1"}, lambda tag: False
    )
    assert result["tag"] == "v3.0.0-rc.1"
    assert result["previous_tag"] == "v2.0.1"
    assert result["branch"] == "release/readme-v3.0.0-rc.1"


def test_manual_plan_refuses_existing_tag():
    with pytest.raises(planner.ReleaseError):
        planner.manual_plan("v3.0.0", {"tag_name": "v2.0.1"}, lambda tag: True)
