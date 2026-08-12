#!/usr/bin/env python3
"""Bump the patch version of every plugin whose files are staged for commit.

Why this exists
---------------
An installed plugin lives at

    ~/.claude/plugins/cache/<marketplace>/<plugin>/<version>/

The path is keyed by the version string, so `claude plugin update` reports
"already at the latest version" and does nothing whenever the version is
unchanged, no matter how far the content has drifted. Editing plugin files and
committing without a bump therefore leaves every install silently running old
code, and nothing reports it: the drift only surfaces when someone diffs an
install against the marketplace clone by hand and finds it commits behind.

This hook removes the discipline requirement: you cannot commit a change to a
plugin without minting a new cache key for it.

What it touches
---------------
`claude plugin tag` validates that these two agree, so both are updated:

    <plugin>/.claude-plugin/plugin.json   the "version" field
    .claude-plugin/marketplace.json       the matching plugins[] entry

Behaviour
---------
* Only plugins with staged changes are bumped.
* A plugin whose version you already changed by hand in this commit is left
  alone, so explicit minor/major bumps are respected.
* A plugin not present in HEAD (a brand new one) is left alone.
* Changes outside plugin directories (docs/, README, this script) bump nothing.
* Bumped files are re-staged, so the commit includes them.

Known wart: `git commit --amend` compares against the commit being amended,
which already carries the bump, so an amend bumps again. Version inflation is
harmless here because the version is only ever used as a cache key.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

_VERSION_KV = re.compile(r'"version"\s*:\s*"([^"\\]*)"')


def set_top_level_version(text: str, new: str) -> str | None:
    """Replace the top-level "version" value, leaving all other bytes intact.

    Deliberately not a plain regex or a json round-trip:

    * A regex on the whole file would hit the wrong field. A manifest may carry
      a nested version elsewhere, such as a requirements.python.version of
      ">=3.10", which must not be rewritten as the plugin version.
    * A json.dumps round-trip would reformat any manifest that keeps "author"
      inline, turning a one-line bump into a noisy diff.

    So walk the raw text tracking brace depth outside of strings, and rewrite
    only the "version" key sitting at depth 1. Returns None if not found.
    """
    depth = 0
    in_str = False
    escaped = False
    i = 0
    while i < len(text):
        ch = text[i]
        if in_str:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_str = False
        elif ch == '"':
            if depth == 1:
                match = _VERSION_KV.match(text, i)
                if match:
                    return text[: match.start(1)] + new + text[match.end(1) :]
            in_str = True
        elif ch in "{[":
            depth += 1
        elif ch in "}]":
            depth -= 1
        i += 1
    return None


def dump(obj: object) -> str:
    # ensure_ascii=False matters: several descriptions carry Greek text and
    # typographic dashes, and the default would rewrite them as \uXXXX escapes
    # across the whole file.
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], capture_output=True, text=True, check=True
    ).stdout.strip()


def git_ok(*args: str) -> tuple[bool, str]:
    proc = subprocess.run(["git", *args], capture_output=True, text=True)
    return proc.returncode == 0, proc.stdout.strip()


def bump_patch(version: str) -> str | None:
    parts = version.split(".")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        return None
    parts[2] = str(int(parts[2]) + 1)
    return ".".join(parts)


def main() -> int:
    root = Path(git("rev-parse", "--show-toplevel"))

    staged = [
        line
        for line in git(
            "diff", "--cached", "--name-only", "--diff-filter=ACMR"
        ).splitlines()
        if line
    ]
    if not staged:
        return 0

    # A staged path belongs to a plugin when its first path component is a
    # directory carrying a plugin manifest.
    affected: set[str] = set()
    for path in staged:
        top = path.split("/", 1)[0]
        if (root / top / ".claude-plugin" / "plugin.json").is_file():
            affected.add(top)
    if not affected:
        return 0

    market_path = root / ".claude-plugin" / "marketplace.json"
    market = json.loads(market_path.read_text())
    entries = {e["name"]: e for e in market.get("plugins", []) if "name" in e}

    bumped: list[tuple[str, str, str]] = []
    for name in sorted(affected):
        manifest_rel = f"{name}/.claude-plugin/plugin.json"
        manifest_path = root / manifest_rel
        manifest_text = manifest_path.read_text()
        current = json.loads(manifest_text).get("version")
        if not current:
            print(f"  ! {name}: no version field, skipped", file=sys.stderr)
            continue

        ok, head_blob = git_ok("show", f"HEAD:{manifest_rel}")
        if not ok:
            # New plugin, not yet in HEAD. Leave its initial version alone.
            continue
        head_version = json.loads(head_blob).get("version")

        if head_version != current:
            # Already bumped by hand in this commit. Respect it, but make sure
            # the marketplace entry agrees.
            if name in entries and entries[name].get("version") != current:
                entries[name]["version"] = current
                bumped.append((name, head_version or "?", current))
            continue

        new = bump_patch(current)
        if new is None:
            print(
                f"  ! {name}: version {current!r} is not X.Y.Z, skipped",
                file=sys.stderr,
            )
            continue

        rewritten = set_top_level_version(manifest_text, new)
        if rewritten is None:
            print(
                f"  ! {name}: no top-level version to rewrite, skipped",
                file=sys.stderr,
            )
            continue
        manifest_path.write_text(rewritten)
        if name in entries:
            entries[name]["version"] = new
        else:
            print(
                f"  ! {name}: no marketplace.json entry, manifest bumped only",
                file=sys.stderr,
            )
        git("add", "--", manifest_rel)
        bumped.append((name, current, new))

    if not bumped:
        return 0

    market_path.write_text(dump(market))
    git("add", "--", ".claude-plugin/marketplace.json")

    print("version bump (install cache key):")
    for name, old, new in bumped:
        print(f"  {name}: {old} -> {new}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
