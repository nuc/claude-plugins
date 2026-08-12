# CLAUDE.md

Guidance for Claude Code when working in this repository.

## What this is

A public Claude Code plugin marketplace. Manifest:
`.claude-plugin/marketplace.json`, marketplace name `nuc-claude-plugins`.

It holds only plugins a stranger could clone, install and use in an empty workspace.
Anything wired to one person's own data or one machine's layout belongs elsewhere.

## The rule that matters

**This repository is public. Every byte committed here is permanent and
world-readable, including anything you later delete, because it stays in the
history.**

Never commit:

- personal data of any kind: names, addresses, phone numbers, IBANs, account or
  customer numbers, dates of birth, tax IDs, medical results, employer details
- workspace state from a `.<plugin>-local/` directory, or a `shared-profile/`
- knowledge files derived from someone's actual documents, as opposed to public
  sources
- screenshots or exports of real accounts, portals or correspondence
- secrets: tokens, API keys, `.env` files, private keys
- absolute paths that leak a home directory, and anything that assumes one specific
  workspace exists

When in doubt, it does not go in.

## Adding a plugin

A plugin brought in from anywhere else, especially one that grew up against real
data, is guilty until audited.

1. **Audit it file by file.** Read every file, not just the ones you expect to be
   dirty. Domain knowledge bases are the usual offenders: they often quote the
   user's own paperwork.
2. **Copy the files, never the git history.** Cherry-picking or merging from
   another repository imports its entire history along with the files. Copy the
   directory in and commit it fresh.
3. **Strip and generalise.** Replace real examples with invented ones. Remove
   hard-coded paths. Make the plugin work in an empty workspace.
4. **Add the `marketplace.json` entry** and set an honest version for a first
   public release (`0.1.0` is fine; do not inherit a version from a private
   lineage nobody here can see).
5. **Check it stands alone.** Clone this repo to a scratch directory, add it as a
   marketplace, install the plugin and use it in an **empty** workspace. Confirm
   it degrades honestly when its optional inputs are missing rather than crashing
   or inventing data, that `plugin.json` and `marketplace.json` agree on the
   version, that it has a README saying what it does and what it needs, and that
   nothing in it assumes a directory that exists on one machine only.

## Conventions

- One directory per plugin, kebab-case, matching its `plugin.json` name.
- `version` in `<plugin>/.claude-plugin/plugin.json` and in
  `.claude-plugin/marketplace.json` must agree.
- The pre-commit hook in `.githooks/` bumps the patch version of any plugin you
  touch. Enable it with `git config core.hooksPath .githooks`. Bypass a single
  commit with `--no-verify`, and only for changes that touch no plugin.
- Descriptions are one line, imperative, and say what the plugin does rather than
  what it is.
- The repository is MIT (`LICENSE`). A plugin arriving under a different license
  carries its own `LICENSE` in its own directory, and the README says so.
