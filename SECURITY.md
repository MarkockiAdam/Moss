# Security policy

## Supported versions

Moss is built from source, so only the latest commit on `main` gets security fixes. Pull and rebuild (`scripts/install.sh`) to get them.

| Version | Supported |
|---|---|
| `main` (0.2.x) | Yes |
| Anything older | No |

## Reporting a vulnerability

Please **do not open a public issue** for a security problem.

Report it privately through GitHub: on the repository's **Security** tab, choose **Report a vulnerability**. If that option isn't there, contact the maintainer, [@MarkockiAdam](https://github.com/MarkockiAdam), through GitHub and ask for a private channel; don't include the details in a public message.

Please include:

- what the problem is and what an attacker could do with it,
- the steps to reproduce it, ideally with a small example library or file,
- the Moss commit you tested (`git rev-parse HEAD`) and your macOS version.

You should get a first reply within a week. Moss is a one-person project, so a fix may take longer; you'll be kept up to date, and credited in the changelog unless you'd rather not be.

## What is in scope

Moss reads and writes local files, so the things that matter most are:

- a crafted note, Markdown file, `.sqlite` database, board or import (Obsidian, SiYuan, Typora …) that crashes Moss, runs code, or reads or writes files outside the library;
- links (`quietmd://` and relative file links) that do more than open what they point to;
- anything that sends your notes, calendar or clipboard off your computer.

Problems in a dependency are welcome too; they'll be passed upstream. If the problem is in code Moss shares with [Quiet.md](https://github.com/s1dashu/quiet-md), please report it to Quiet.md as well.

## How Moss handles your data

Moss has no account, no server, no usage statistics and no update check; see [Privacy](README.md#privacy) in the README.
