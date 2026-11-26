<h1 align="center">Moss</h1>

<p align="center">
  <img src="assets/branding/app-icon.png" width="128" alt="Moss's icon: Mossy, a round green moss sprite with a sprout, on a meadow">
</p>

<p align="center"><b>Notes, classes and deadlines in one calm place.</b><br>
A fast, native notes app for students, built with Rust and GPUI. Your notes are real files on your computer.</p>

## What it does

- **Notes that are just files.** Every folder in the sidebar is a real folder, every note a file named after its title (`.md` or `.xml`), in `~/Documents/Moss` by default. Sync them with iCloud, Git or anything else.
- **A schedule for your week.** Classes that repeat every week, assignments, exams and events, laid out over all 24 hours, with what is on now, what is next, and what is due.
- **Google and Apple calendars.** On a Mac, every calendar the Mac syncs (iCloud, Google …) shows in the schedule in its own colour, and you can add, change and delete events there.
- **Notes tied to lectures.** Make a note for a lecture or an event in one click, link an existing one, and get back to the note from the calendar (and the calendar from the note).
- **Tasks from inside a note.** Add an assignment or exam from the note it belongs to; its course comes from the note's folder.
- **Folders by colour.** Give each course folder its colour; the schedule uses it.
- **A meadow.** The pixel-art meadow from the welcome screen sits behind the sidebar, and every schedule sheet opens over it, blurred.
- Plus everything the editor brings: Markdown that formats itself, tables, LaTeX, code, whiteboards, version history, themes in CSS.

## Build and run

You need Rust (the version in `rust-toolchain.toml` installs itself through `rustup`) and, on a Mac, Xcode.

```sh
cargo build --release
QUIET_MD_HOME="$HOME/Documents/Moss Dev" zsh scripts/preview.sh   # opens "Moss Preview" on a test library
```

`QUIET_MD_HOME` keeps a test library apart from your real notes. Before committing, `scripts/check.sh` runs the tests and the linter.

## Credits

Moss began as a fork of [Quiet.md](https://github.com/s1dashu/quiet-md) by s1dashu, under the MIT license; that license, with its copyright notice, is in [LICENSE](LICENSE). Third-party code, fonts and assets are listed in [THIRD_PARTY.md](THIRD_PARTY.md); the Nucleo icons there are under their own commercial license, not MIT.
