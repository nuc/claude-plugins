#!/usr/bin/env bash
# Pull the marketplace, then update every installed plugin from it.
#
# The pre-commit hook guarantees each change mints a new version (the install
# cache is keyed by version); this script is the other half of the loop, making
# installs actually pick those versions up. Safe to run repeatedly.
#
#   ./scripts/refresh-installed-plugins.sh            # nuc-claude-plugins
#   ./scripts/refresh-installed-plugins.sh some-market
#
# Claude Code applies an updated plugin on the NEXT session, not the current
# one, so run this and restart.
set -euo pipefail

MARKET="${1:-nuc-claude-plugins}"
INSTALLED="$HOME/.claude/plugins/installed_plugins.json"
KNOWN="$HOME/.claude/plugins/known_marketplaces.json"

if [ ! -f "$INSTALLED" ]; then
  echo "no installed_plugins.json at $INSTALLED" >&2
  exit 1
fi

# Where the marketplace manifest actually lives, per the registry.
#
# It is NOT always $HOME/.claude/plugins/marketplaces/$MARKET: that path only
# holds git-source marketplaces. A "directory" source, which is what you get
# when you add a local clone as a marketplace to develop against, points
# installLocation straight at the working repo and never gets a clone.
# Assuming the clone path made the manifest unreadable, which silently
# disabled orphan detection below rather than failing visibly.
MARKET_ROOT=$(
  python3 - "$KNOWN" "$MARKET" <<'PY'
import json, os, sys
known, market = sys.argv[1], sys.argv[2]
if os.path.isfile(known):
    entry = json.load(open(known)).get(market) or {}
    loc = entry.get("installLocation")
    if loc:
        print(loc)
        raise SystemExit
# Fall back to the git-clone convention when the registry has nothing to say.
print(os.path.expanduser(f"~/.claude/plugins/marketplaces/{market}"))
PY
)

echo "==> updating marketplace: $MARKET"
claude plugin marketplace update "$MARKET"

# Emit one "name<TAB>scope<TAB>projectPath<TAB>orphan" record per install.
#
# Scope matters: a plugin installed at "local" scope belongs to a specific
# project and `claude plugin update` fails with "not installed at scope user"
# unless both -s and the working directory match. Orphans (installed, but no
# longer listed in the marketplace) are reported rather than counted as
# failures, since no amount of updating will find them.
RECORDS=$(
  python3 - "$INSTALLED" "$MARKET" "$MARKET_ROOT" <<'PY'
import json, os, sys
installed_path, market, market_root = sys.argv[1], sys.argv[2], sys.argv[3]
data = json.load(open(installed_path))
plugins = data.get("plugins", data)

# An unreadable manifest must be loud. Orphan detection below is written as
# "listed and name not in listed", so an empty set marks everything ok and the
# check evaporates without a word: an orphan then reaches `claude plugin
# update` and reports as a hard failure instead of a skip.
listed = set()
manifest = os.path.join(market_root, ".claude-plugin", "marketplace.json")
if os.path.isfile(manifest):
    listed = {
        e["name"]
        for e in json.load(open(manifest)).get("plugins", [])
        if "name" in e
    }
if not listed:
    print(
        f"    ! cannot read plugin list from {manifest}\n"
        f"    ! orphan detection is OFF; plugins dropped from {market} will "
        f"report as update failures",
        file=sys.stderr,
    )

for key in sorted(plugins):
    if not key.endswith("@" + market):
        continue
    name = key.split("@")[0]
    for entry in (plugins[key] if isinstance(plugins[key], list) else [plugins[key]]):
        # "-" rather than "" for an absent project path: tab counts as IFS
        # whitespace, so bash's `read` collapses consecutive tabs into one
        # delimiter and an empty field would shift every later field left.
        print(
            "\t".join(
                [
                    key,
                    entry.get("scope", "user"),
                    entry.get("projectPath") or "-",
                    "orphan" if listed and name not in listed else "ok",
                ]
            )
        )
PY
)

if [ -z "$RECORDS" ]; then
  echo "no installed plugins from $MARKET"
  exit 0
fi

updated=0
current=0
orphaned=0
failed=0
start_dir=$PWD

while IFS=$'\t' read -r key scope project state; do
  [ -n "$key" ] || continue

  if [ "$state" = "orphan" ]; then
    echo "    - $key: installed but no longer in $MARKET, skipped"
    orphaned=$((orphaned + 1))
    continue
  fi

  # A local-scope install only resolves from inside its own project.
  target_dir=$start_dir
  if [ "$scope" = "local" ] || [ "$scope" = "project" ]; then
    if [ "$project" != "-" ] && [ -d "$project" ]; then
      target_dir=$project
    else
      echo "    ! $key: $scope scope but project path missing ($project)" >&2
      failed=$((failed + 1))
      continue
    fi
  fi

  out=$(cd "$target_dir" && claude plugin update "$key" -s "$scope" 2>&1) || {
    echo "$out" | sed 's/^/      /' >&2
    echo "    ! $key: update failed" >&2
    failed=$((failed + 1))
    continue
  }

  if echo "$out" | grep -q "updated from"; then
    echo "    ✔ $(echo "$out" | grep 'updated from' | sed 's/^[^"]*//')"
    updated=$((updated + 1))
  else
    current=$((current + 1))
  fi
done <<EOF
$RECORDS
EOF

echo
echo "updated $updated, already current $current, orphaned $orphaned, failed $failed"
if [ "$failed" -gt 0 ]; then
  exit 1
fi
if [ "$updated" -gt 0 ]; then
  echo "Restart Claude Code for the updates to take effect."
fi
