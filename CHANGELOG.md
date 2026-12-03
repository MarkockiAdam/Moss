# Changelog

All notable changes to Moss are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/). Moss shares its version numbers with the Quiet.md release it is based on.

For changes in the editor Moss grew from, see [Quiet.md's release notes](docs/releases/).

## [Unreleased]

### Added
- Open-source project documentation: code of conduct, security policy, support guide, this changelog, and issue and pull request templates.

### Fixed
- Course tags in the Assignments table take their course folder's colour.

## [0.2.0] - 2026-11-30

The first version of Moss, a notes app for students, built on Quiet.md 0.2.0.

### Added
- **Schedule:** classes that repeat every week or happen once, assignments, exams and events over all 24 hours, with what is on now, next and due. A class can be put on a chosen calendar.
- **Calendar sync** with every calendar the Mac syncs (iCloud, Google …), in both directions, through EventKit.
- **Assignments database:** the schedule's assignments live in `Assignments.sqlite` in the library, editable as a table; edits made in the table and in the schedule are merged.
- **Notes linked** to a lecture, an assignment or an exam, from the schedule and from the note.
- **Lecture summaries** from a Wispr Flow summary on the clipboard, in Polish or English, from File › New Lecture Summary, a lecture's card or a folder's New menu. A guide explains them.
- **Home** shows every open folder, with the Schedule beside it at the top of the sidebar.
- **Folder colours**, used by the schedule.
- **Twenty pixel-art scenes** behind the sidebar and under schedule sheets, including Kraków, Paris, Tokyo, New York, San Francisco, London, Rome and Barcelona, picked in Settings › Appearance or on the welcome screen.
- **Welcome screen** that can be shown again from Settings or with ⌘⌥⇧O.
- **OpenDyslexic** bundled, as a font for notes and for the whole interface.
- Open older Quiet.md libraries with Open Folder.
- `scripts/install.sh` installs Moss as `/Applications/Moss.app`.
- The Moss name and icon (Mossy), and the default library `~/Documents/Moss`.

### Changed
- Merged Quiet.md 0.2.0 and later (`s1dashu/quiet-md` main at `668f201`): databases, Focus and Typewriter modes, text zoom, a clearer dark mode and the `quiet` command-line tool. Moss now follows Quiet.md with ordinary `git merge`.
- Moving pages and folders between top-level folders uses Quiet.md's own implementation, which keeps links, pictures and version history, with ⌘Z to undo.
- The sidebar indents what a top-level folder holds.
- The update notes after upgrading list Moss's changes.

### Removed
- Anonymous usage statistics: switched off unless Moss is built with its own `QUIET_TELEMETRY_URL`.
- The update check: Moss never asks Quiet.md's server for updates. Settings says where new versions are released instead.

[Unreleased]: https://github.com/MarkockiAdam/Moss/compare/316d833...main
[0.2.0]: https://github.com/MarkockiAdam/Moss/tree/316d833
