# Moss documentation

Start with the [README](../README.md) to install and use Moss, and with [CONTRIBUTING.md](../CONTRIBUTING.md) to work on it. Much of this documentation comes from [Quiet.md](https://github.com/s1dashu/quiet-md), the editor Moss is built on, and still uses its name; the design notes in `design/` are mostly in Chinese.

## Using and extending Moss

| Document | Contents |
|---|---|
| [THEMES.md](THEMES.md) | Writing document themes in CSS: selectors, properties, named colours |
| [FONTS.md](FONTS.md) | Downloadable fonts |
| [AGENT_INSTALL.md](AGENT_INSTALL.md) | Setting up the `quiet` command-line tool for an AI agent |

## How it works

| Document | Contents |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | Layers, the editing flow, invariants, undo, rendering, the module map |
| [FORMAT.md](FORMAT.md) | Library layout, index recovery, DocxXML read and write rules |
| [UPDATES.md](UPDATES.md) | Quiet.md's update mechanism (switched off in Moss) |
| [PERFORMANCE.md](PERFORMANCE.md) | Editor performance benchmarks |
| [MEMORY.md](MEMORY.md) | Memory experiments |
| [ICONS.md](ICONS.md) | Every icon and where it is used |

## Working on the code

| Document | Contents |
|---|---|
| [../CONTRIBUTING.md](../CONTRIBUTING.md) | Building, testing, packaging |
| [../AGENTS.md](../AGENTS.md) | Code style and rules, for people and coding agents |
| [../tools/harness/README.md](../tools/harness/README.md) | Scripted UI runs and screenshots |
| [../vendor/PATCHES.md](../vendor/PATCHES.md) | The vendored GPUI (Zed) tree and its patches |
| [design/DESIGN_SYSTEM.md](design/DESIGN_SYSTEM.md) | The design system: colours, geometry, shadows |
| [design/COMPONENTS.md](design/COMPONENTS.md) | The component library |

## Release notes

Moss's changes are in [CHANGELOG.md](../CHANGELOG.md). Quiet.md's release notes, for the editor underneath, are in [releases/](releases/).
