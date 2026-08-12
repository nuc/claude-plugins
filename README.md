# claude-plugins

A marketplace of [Claude Code](https://claude.com/claude-code) plugins.

## Install

```
/plugin marketplace add nuc/claude-plugins
/plugin install room-plan@nuc-claude-plugins
```

Then `/plugin` to list what is installed, and `/plugin update <plugin>` to pull a
newer version.

## Plugins

| plugin | what it does |
|---|---|
| **[room-plan](room-plan)** | Measure a real room from a 3D scan and lay it out. Per-wall clear runs, windows told from doors by where their opening starts, the furniture already in the way, then a dimensioned floor plan and a publishable sheet. |

## What a plugin looks like

```
<plugin>/
├── .claude-plugin/
│   └── plugin.json      name, description, version
├── agents/              agent definitions, optional
├── commands/            slash commands, optional
├── skills/              skills, optional
├── hooks/               hooks, optional
└── README.md            what it is and how to use it
```

Every plugin also needs an entry in `.claude-plugin/marketplace.json`:

```json
{
  "name": "<plugin>",
  "source": "./<plugin>",
  "description": "one line, in the imperative",
  "version": "0.1.0"
}
```

The `version` in `plugin.json` and the one in `marketplace.json` must agree;
`claude plugin tag` validates it.

## Developing

Enable the version-bump hook once per clone:

```bash
git config core.hooksPath .githooks
```

It bumps the patch version of every plugin you touch, because an installed plugin
lives at `~/.claude/plugins/cache/<marketplace>/<plugin>/<version>/`. The path is
keyed by the version, so committing a change without bumping leaves every install
silently running the old code while `/plugin update` reports it is already current.
`scripts/bump_changed_plugins.py` carries the full rationale.

`scripts/refresh-installed-plugins.sh` re-syncs local installs against this clone.

## License

[MIT](LICENSE).
