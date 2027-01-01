#!/usr/bin/env python3
"""Generate annotated release tag notes from changes since the previous tag."""

import json
import os
import re
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
MAX_EXCERPT_LINES = 10
MAX_EXCERPT_CHARS = 1500
README_PR_TITLE = "Update README versions for "
README_PR_BRANCH = "release/readme-"


def github_get(path):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "hover-dns-updater-release-notes",
    }
    token = os.environ.get("GITHUB_TOKEN", "")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(f"{API}{path}", headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def excerpt(body, max_lines=MAX_EXCERPT_LINES, max_chars=MAX_EXCERPT_CHARS):
    lines = [line.strip() for line in COMMENT.sub("", body or "").splitlines()]
    lines = [line for line in lines if line]
    if not lines:
        return [], False
    selected = lines[:max_lines]
    truncated = len(lines) > max_lines
    rendered = []
    used = 0
    for line in selected:
        if used + len(line) > max_chars:
            truncated = True
            remaining = max_chars - used
            if remaining > 1:
                rendered.append(line[: remaining - 1].rstrip() + "…")
            break
        rendered.append(line)
        used += len(line) + 1
    return rendered, truncated


def is_renovate(pr):
    user = pr.get("user") if isinstance(pr, dict) else None
    return isinstance(user, dict) and user.get("login") == "renovate[bot]"


def is_readme_release_pr(pr):
    if not isinstance(pr, dict):
        return False
    head = pr.get("head") if isinstance(pr.get("head"), dict) else {}
    return str(head.get("ref", "")).startswith(README_PR_BRANCH) or str(
        pr.get("title", "")
    ).startswith(README_PR_TITLE)


def pull_request_item(pr):
    item = {
        "title": pr.get("title") or "",
        "url": pr.get("html_url") or "",
        "excerpt": [],
        "excerpt_more": False,
    }
    if not is_renovate(pr):
        item["excerpt"], item["excerpt_more"] = excerpt(pr.get("body") or "")
    return item


def commit_item(commit):
    message = str((commit.get("commit") or {}).get("message") or "")
    lines = message.splitlines()
    return {
        "title": lines[0] if lines else "",
        "url": commit.get("html_url") or "",
        "excerpt": [],
        "excerpt_more": False,
    }


def render_notes(tag, previous_tag, items):
    lines = [tag, ""]
    lines.append(f"Changes since {previous_tag}:" if previous_tag else "Changes:")
    lines.append("")
    if not items:
        lines.append("- No pull requests recorded.")
    for item in items:
        lines.append(f"- {item['title']}")
        for line in item.get("excerpt", []):
            lines.append(f"  {line}")
        if item.get("excerpt_more"):
            lines.append("  …")
        lines.append(f"  {item['url']}")
    return "\n".join(lines) + "\n"


def collect_items(repository, previous_tag):
    if not previous_tag:
        return []
    comparison = github_get(f"/repos/{repository}/compare/{previous_tag}...main")
    commits = comparison.get("commits") if isinstance(comparison, dict) else None
    items = []
    seen = set()
    for commit in commits or []:
        if not isinstance(commit, dict):
            continue
        sha = commit.get("sha")
        pulls = github_get(f"/repos/{repository}/commits/{sha}/pulls")
        pr = None
        for candidate in pulls if isinstance(pulls, list) else []:
            if (
                isinstance(candidate, dict)
                and (candidate.get("base") or {}).get("ref") == "main"
            ):
                pr = candidate
                break
        if pr is None:
            items.append(commit_item(commit))
            continue
        number = pr.get("number")
        if number in seen:
            continue
        seen.add(number)
        if is_readme_release_pr(pr):
            continue
        items.append(pull_request_item(pr))
    return items


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) not in (1, 2):
        print("Usage: generate-release-notes.py TAG [PREVIOUS_TAG]", file=sys.stderr)
        return 2
    tag = argv[0]
    previous_tag = argv[1] if len(argv) == 2 else ""
    repository = os.environ.get("GITHUB_REPOSITORY", "")
    if not repository:
        print("ERROR: GITHUB_REPOSITORY must be set", file=sys.stderr)
        return 1
    try:
        items = collect_items(repository, previous_tag)
    except (urllib.error.URLError, OSError, json.JSONDecodeError) as error:
        print(f"ERROR: could not collect release notes: {error}", file=sys.stderr)
        return 1
    sys.stdout.write(render_notes(tag, previous_tag, items))
    return 0


if __name__ == "__main__":
    sys.exit(main())
