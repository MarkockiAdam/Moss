<h1 align="center">Moss</h1>

<p align="center">
  <img src="assets/branding/app-icon.png" width="128" alt="Moss's icon: Mossy, a round green moss sprite with a sprout, on a meadow">
</p>

<p align="center"><b>Notes, classes and deadlines in one calm place.</b><br>
A fast, native notes app for students, built with Rust and GPUI. Your notes are real files on your computer.</p>

<p align="center">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-2f7d4a"></a>
  <img alt="Version 0.2.0" src="https://img.shields.io/badge/version-0.2.0-2f7d4a">
  <img alt="Platform: macOS" src="https://img.shields.io/badge/platform-macOS%2013%2B-555">
  <img alt="Written in Rust" src="https://img.shields.io/badge/made%20with-Rust-555">
  <a href="https://markockidev.github.io/Moss-Website/"><img alt="Website" src="https://img.shields.io/badge/website-Moss-2f7d4a"></a>
</p>

<p align="center">
  <a href="#features">Features</a> ·
  <a href="#install">Install</a> ·
  <a href="#using-moss">Using Moss</a> ·
  <a href="#privacy">Privacy</a> ·
  <a href="#documentation">Documentation</a> ·
  <a href="#contributing">Contributing</a> ·
  <a href="#license-and-credits">License</a>
</p>

---

## Features

**Your notes**
- **Notes that are just files.** Every folder in the sidebar is a real folder, every note a file named after its title (`.md` or `.xml`), in `~/Documents/Moss` by default. Sync them with iCloud, Git or anything else; nothing is locked in a database.
- **Home** shows every folder you have open, with the Schedule beside it at the top of the sidebar.
- **Folders by colour.** Give each course folder a colour; the schedule and the assignments use it.
- **Move anything between top-level folders**, with its pictures, links and version history, and undo it with ⌘Z.

**Your week**
- **A schedule.** Classes that repeat every week (or happen once), assignments, exams and events, laid out over all 24 hours, with what is on now, what is next and what is due.
- **Google and Apple calendars.** On a Mac, every calendar the Mac syncs (iCloud, Google …) shows in the schedule in its own colour, and you can add, change and delete events there.
- **Assignments as a database.** Assignments live in one table in your library (`Assignments.sqlite`): sort, filter and edit them like any database, and the schedule reads and writes the same rows.
- **Notes tied to lectures.** Make a note for a lecture or an event in one click, link an existing one, and get from the calendar to the note and back.
- **Lecture summaries.** Copy a summary from Wispr Flow (or any similar tool) and choose *Lecture summary*: Moss turns it into a page with the key idea, topics, next steps as to-dos, decisions and space for your own notes. Polish and English summaries are recognised.

**The editor**
- Markdown that formats itself, tables, databases, LaTeX, code, whiteboards, images side by side, version history, and document themes in CSS.
- Focus, Typewriter and Paragraph Focus modes; zoom for the note's text alone; dark mode.
- **OpenDyslexic** is bundled and can be the font for your notes and for the whole interface (Settings › Appearance).

**A calm place**
- Twenty pixel-art scenes (a meadow, Sakura Hill, Northern Lights, Kraków, Paris, Tokyo, New York, London, Rome, Barcelona and more) sit behind the sidebar and under every schedule sheet. Pick one in Settings › Appearance or on the welcome screen (⌘⌥⇧O).

## Install

Moss has no signed download yet, so you build it from source. It takes a few minutes the first time.

### Requirements

- macOS 13 or later (Moss is developed and used on macOS; see [Platform support](#platform-support))
- Xcode or the Xcode Command Line Tools
- [Rust](https://rustup.rs) through `rustup`; the exact version in `rust-toolchain.toml` installs itself

### Build and install

```sh
git clone https://github.com/MarkockiAdam/Moss.git
cd Moss
scripts/install.sh
```

`scripts/install.sh` builds a release binary, puts it in `/Applications/Moss.app`, and opens it. Run it again after `git pull` to update; it replaces a running Moss and keeps your notes and calendar access.

To build without installing:

```sh
cargo build --release --locked
./target/release/quiet_md
```

(The binary is still called `quiet_md`, after the project Moss grew from.)

### Platform support

| Platform | Status |
|---|---|
| macOS (Apple Silicon) | Developed and used every day |
| macOS (Intel) | Builds; not tested on real hardware |
| Windows, Linux | Inherited from Quiet.md and still compiled, but not tested as Moss. Calendar sync is macOS only. |

## Using Moss

On first launch Moss opens a welcome screen, then a library of short guides in your notes folder: documents, Markdown files, boards, databases, the schedule, lecture summaries and personalising Moss. They are ordinary notes; read them, change them, delete them.

Some shortcuts to start with:

| | |
|---|---|
| ⌘N | New page |
| ⌘J | Search |
| ⌘F | Find in the page |
| ⌘. | Focus mode |
| ⌘⇧T | Typewriter mode |
| ⌃⌘D | Dark / light |
| ⌘⌥⇧O | Show the welcome screen again |

Every shortcut can be changed or cleared in Settings › Shortcuts.

### Where things are kept

| What | Where |
|---|---|
| Your notes | `~/Documents/Moss` (an existing `~/Documents/Quiet.md` library is opened as it is) |
| Assignments | `Assignments.sqlite` at the top of your library |
| Schedule (classes, exams, events) and app settings | `~/Library/Application Support/moss/settings` |

Set `QUIET_MD_HOME` to open another library, for example a test one:

```sh
QUIET_MD_HOME="$HOME/Documents/Moss Test" ./target/release/quiet_md
```

## Privacy

- **Everything stays on your computer.** Notes, schedule and assignments are local files. Moss has no account and no server.
- **No usage statistics.** The anonymous counts Quiet.md sends are switched off in Moss; nothing is sent unless you build it with your own `QUIET_TELEMETRY_URL`.
- **No update check.** Moss never contacts Quiet.md's update server. New versions come from this repository.
- **Calendars** are read and written through macOS's own calendar access (EventKit), only after you allow it, and never leave your Mac through Moss.
- **The clipboard** is read only when you choose *Lecture summary*.

## Documentation

| Document | Contents |
|---|---|
| [CHANGELOG.md](CHANGELOG.md) | What changed in each version |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Building, testing, code style and how to send a change |
| [docs/README.md](docs/README.md) | Index of the technical documentation |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Layers, the editing flow, invariants, undo, rendering, the module map |
| [docs/FORMAT.md](docs/FORMAT.md) | Library layout and the DocxXML document format |
| [docs/THEMES.md](docs/THEMES.md) | Writing document themes in CSS |
| [SECURITY.md](SECURITY.md) | Reporting a vulnerability |
| [SUPPORT.md](SUPPORT.md) | Getting help, reporting bugs, asking for features |
| [THIRD_PARTY.md](THIRD_PARTY.md) | Third-party code, fonts, icons and their licenses |

## Contributing

Bug reports, ideas and pull requests are welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md), and please follow the [Code of Conduct](CODE_OF_CONDUCT.md). For a larger change, open an issue first so we can agree on the approach.

## Project status

Moss is a young, one-person student project. It is used every day, but expect rough edges, and keep a backup of notes that matter (they are plain files, so any backup tool works). Moss follows [Quiet.md](https://github.com/s1dashu/quiet-md) and merges its updates; see [CHANGELOG.md](CHANGELOG.md).

## License and credits

Moss is released under the [MIT License](LICENSE).

Moss began as a fork of [Quiet.md](https://github.com/s1dashu/quiet-md) by s1dashu, also under the MIT license; its copyright notice is kept in [LICENSE](LICENSE), and the editor, document engine and most of the app are their work. The interface is built on [GPUI](https://github.com/zed-industries/zed) from the Zed editor. Third-party code, fonts and assets are listed in [THIRD_PARTY.md](THIRD_PARTY.md); the Nucleo icons there are under their own license, not MIT. OpenDyslexic is under the SIL Open Font License.
