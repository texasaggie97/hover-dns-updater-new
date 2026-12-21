#!/usr/bin/env python3
"""Update the README version row for an already-pushed release tag."""

import re
import sys
from pathlib import Path

VERSION = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
SUFFIX = r"-[0-9A-Za-z]+(?:[.-][0-9A-Za-z]+)*"
TAG = re.compile(rf"v({VERSION})({SUFFIX})?")
ROW = re.compile(
    rf"\|[ \t]*Versions[ \t]*\|[ \t]*v([0-9]+\.[0-9]+\.[0-9]+)"
    rf"(?:[ \t]*,[ \t]*v[0-9]+\.[0-9]+\.[0-9]+{SUFFIX})?[ \t]*\|"
)


def update_readme(tag, path):
    match = TAG.fullmatch(tag)
    if not match or len(tag) > 128:
        raise ValueError(f"Invalid release tag: {tag}")

    text = path.read_text()
    lines = text.splitlines(keepends=True)
    version_rows = [
        i for i, line in enumerate(lines) if re.match(r"\|[ \t]*Versions[ \t]*\|", line)
    ]
    if len(version_rows) != 1:
        raise ValueError("README.md must contain exactly one valid Versions row.")

    index = version_rows[0]
    row = ROW.fullmatch(lines[index].rstrip("\r\n"))
    if not row:
        raise ValueError("README.md must contain exactly one valid Versions row.")

    current = row.group(1)
    version, suffix = match.groups()
    if suffix:
        candidate = tuple(int(part) for part in version.split("."))
        stable = tuple(int(part) for part in current.split("."))
        value = f"v{current}, {tag}" if candidate > stable else f"v{current}"
    else:
        value = tag

    row_length = len(lines[index].rstrip("\r\n"))
    newline = lines[index][row_length:]
    lines[index] = f"| Versions | {value} |{newline}"
    updated = "".join(lines)
    if updated != text:
        path.write_text(updated)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: update-release-readme.py TAG README")
    try:
        update_readme(sys.argv[1], Path(sys.argv[2]))
    except (OSError, ValueError) as error:
        sys.exit(str(error))
