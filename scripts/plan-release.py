#!/usr/bin/env python3
"""Decide the next release tag for a scheduled or manually requested release.

Writes GitHub Actions outputs: skip, tag, previous_tag, branch, reason.
"""

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
RELEASE_TAG = re.compile(
    r"^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
    r"(-[0-9A-Za-z]+([.-][0-9A-Za-z]+)*)?$"
)
STABLE_TAG = re.compile(r"^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")
REPOSITORY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*$")
MAX_TAG_LENGTH = 128


class ReleaseError(Exception):
    """Unexpected state that needs a human decision."""


def github_get(path):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "hover-dns-updater-release",
    }
    token = os.environ.get("GITHUB_TOKEN", "")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(f"{API}{path}", headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def validate_tag(tag):
    if (
        not isinstance(tag, str)
        or not RELEASE_TAG.fullmatch(tag)
        or len(tag) > MAX_TAG_LENGTH
    ):
        raise ReleaseError(
            f"Invalid release tag: {tag!r} (expected vMAJOR.MINOR.PATCH "
            "with an optional prerelease suffix)"
        )
    return tag


def next_patch_tag(tag):
    match = STABLE_TAG.fullmatch(tag or "")
    if not match:
        raise ReleaseError(
            f"latest release tag {tag!r} is not a stable vMAJOR.MINOR.PATCH tag"
        )
    major, minor, patch = (int(part) for part in match.groups())
    return f"v{major}.{minor}.{patch + 1}"


def planned(tag, previous_tag):
    return {
        "skip": "false",
        "tag": tag,
        "previous_tag": previous_tag or "",
        "branch": f"release/readme-{tag}",
        "reason": "",
    }


def skipped(reason):
    return {
        "skip": "true",
        "tag": "",
        "previous_tag": "",
        "branch": "",
        "reason": reason,
    }


def scheduled_plan(latest, comparison, exists):
    if not isinstance(latest, dict) or not latest.get("tag_name"):
        raise ReleaseError("no GitHub releases found; cannot pick the next dot release")
    latest_tag = latest["tag_name"]
    if latest.get("prerelease"):
        return skipped(f"the most recent release {latest_tag} is a prerelease")
    if not STABLE_TAG.fullmatch(latest_tag):
        raise ReleaseError(
            f"latest release tag {latest_tag!r} is not a stable vMAJOR.MINOR.PATCH tag"
        )
    ahead = comparison.get("ahead_by") if isinstance(comparison, dict) else None
    if not isinstance(ahead, int) or isinstance(ahead, bool) or ahead < 0:
        raise ReleaseError(f"could not determine unreleased commits since {latest_tag}")
    if ahead == 0:
        return skipped(f"no unreleased commits on main since {latest_tag}")
    files = comparison.get("files") if isinstance(comparison, dict) else None
    if isinstance(files, list) and files:
        names = {item.get("filename") for item in files if isinstance(item, dict)}
        if names == {"README.md"}:
            return skipped(f"only README.md changed since {latest_tag}")
    next_tag = next_patch_tag(latest_tag)
    if exists(next_tag):
        raise ReleaseError(
            f"tag {next_tag} already exists on GitHub; refusing to move or overwrite it"
        )
    return planned(next_tag, latest_tag)


def manual_plan(tag, latest, exists):
    validate_tag(tag)
    if exists(tag):
        raise ReleaseError(
            f"tag {tag} already exists on GitHub; refusing to move or overwrite it"
        )
    previous = latest.get("tag_name") if isinstance(latest, dict) else ""
    return planned(tag, previous or "")


def fetch_latest(repository):
    releases = github_get(f"/repos/{repository}/releases?per_page=1")
    if not isinstance(releases, list) or not releases:
        return None
    return releases[0] if isinstance(releases[0], dict) else None


def fetch_comparison(repository, base, head="main"):
    return github_get(f"/repos/{repository}/compare/{base}...{head}")


def exists_on_github(repository, tag):
    try:
        github_get(f"/repos/{repository}/git/ref/tags/{tag}")
        return True
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return False
        raise


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--repository", default=os.environ.get("GITHUB_REPOSITORY", ""))
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--scheduled", action="store_true")
    group.add_argument("--tag")
    args = parser.parse_args(argv)
    repository = args.repository
    if not REPOSITORY.fullmatch(repository or ""):
        print(
            "ERROR: --repository or GITHUB_REPOSITORY must be owner/repo",
            file=sys.stderr,
        )
        return 1
    try:
        latest = fetch_latest(repository)
        exists = lambda tag: exists_on_github(repository, tag)  # noqa: E731
        if args.scheduled:
            if latest is None:
                raise ReleaseError(
                    "no GitHub releases found; cannot pick the next dot release"
                )
            comparison = fetch_comparison(repository, latest.get("tag_name", ""))
            result = scheduled_plan(latest, comparison, exists)
        else:
            result = manual_plan(args.tag, latest, exists)
    except (ReleaseError, urllib.error.URLError, OSError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    if result["reason"]:
        print(f"Skipped: {result['reason']}.")
    lines = [
        f"{key}={result[key]}"
        for key in ("skip", "tag", "previous_tag", "branch", "reason")
    ]
    text = "\n".join(lines) + "\n"
    output_path = os.environ.get("GITHUB_OUTPUT")
    if output_path:
        with open(output_path, "a", encoding="utf-8") as handle:
            handle.write(text)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
