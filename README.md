# aged

Keep a file encrypted at rest while you edit it in the clear.

[![CI](https://github.com/8cylinder/aged/actions/workflows/ci.yml/badge.svg)](https://github.com/8cylinder/aged/actions/workflows/ci.yml)
[![License: GPL-2.0-only](https://img.shields.io/badge/license-GPL--2.0--only-blue.svg)](LICENSE)

`aged` is a small command-line wrapper around [age](https://age-encryption.org/)
file encryption. It uses [pyrage](https://github.com/woodruffw/pyrage), the
Python bindings for rage, so the `age` and `rage` commands do not need to be
installed. The plain file stays on disk for editing, and a `.age` copy holds
the encrypted version.

## Requirements

- Python 3.15 or newer.
- bash 4.4 or newer for bash completions.
- bash-completion 2.18 or newer if you want completions to load automatically.
- Linux or macOS. Other POSIX systems work when `pyrage` ships a wheel.
- gitleaks 8.19 or newer to commit ([install instructions](https://github.com/gitleaks/gitleaks#installing)).

## Installation

`aged` is not published on PyPI yet. Install it from a clone:

```console
git clone https://github.com/8cylinder/aged.git
cd aged
make sync
make install
```

`make install` runs `make sync` first, then installs the command with `uv tool
install`, generates bash completions, and installs the man page. It writes only
to your user directories and does not use `sudo`.

## Quick start

Create a key, encrypt a file, and check that the plain copy still matches:

```console
$ aged keygen
ok wrote key to /home/user/.config/aged/age.key
public key: age1...
$ aged encrypt notes.txt
ok encrypted notes.txt -> notes.txt.age
$ aged diff notes.txt
ok notes.txt matches the encrypted copy
```

Edit `notes.txt`, re-encrypt it, and look at the encrypted copy without
writing a plain file:

```console
$ aged diff notes.txt
--- notes.txt
+++ notes.txt (decrypted)
@@ -1 +1 @@
-only on the plain copy
+only in the encrypted copy
warning: notes.txt does not match the encrypted copy
$ aged encrypt --force notes.txt
ok encrypted notes.txt -> notes.txt.age
$ aged view notes.txt
```

Restore the plain file after moving it away:

```console
$ aged decrypt notes.txt
ok decrypted notes.txt.age -> notes.txt
```

## Command reference

Run `aged --help` (or `aged -h`), `aged COMMAND --help`, or `man aged` for
the full reference.

| Command | Description |
|---|---|
| `aged keygen` | Create a new age key file. Refuses to overwrite one. |
| `aged encrypt FILE` | Encrypt `FILE` to `FILE.age`. |
| `aged decrypt FILE` | Decrypt `FILE.age` to `FILE`. |
| `aged diff FILE` | Compare `FILE` with the decrypted copy and exit 1 if they differ. |
| `aged view FILE` | Write the decrypted contents to stdout, through a pager on a terminal. |

Root options must come before the command:

| Option | Description |
|---|---|
| `--version` | Print the version and exit. |
| `--color [auto\|always\|never]` | Control colored output. The default is `auto`. |
| `--completions` | Write the bash completion script, print its path, and exit. |
| `-h`, `--help` | Show help and exit. |

`FILE` may be written with or without the `.age` suffix. Every command that
uses a key accepts `-k/--key PATH`:

| Option | Description |
|---|---|
| `-k`, `--key PATH` | Age key file. Defaults to the app config directory. |
| `-f`, `--force` | Move an existing destination to `<name>.bak` and replace it. |
| `-d`, `--dry-run` | Report what would happen and change nothing. |

Without `--force`, `encrypt` and `decrypt` refuse to replace an existing
destination.

`diff` exits 0 when the files match and 1 when they differ; the warning goes to
stderr and the unified diff goes to stdout. `view` writes raw bytes when stdout
is not a terminal, so it can be piped.

## Key file

`aged keygen` creates an age X25519 key in the platform config directory:

- Linux: `~/.config/aged/age.key`
- macOS: `~/Library/Application Support/aged/age.key`

The directory is created with mode 0700 and the key file with mode 0600. The
file uses the standard `age-keygen` format, so `age`, `rage`, and pyrage can
read it:

```text
# created: 2026-11-19T12:00:00Z
# public key: age1...
AGE-SECRET-KEY-1...
```

Passphrase-protected key files are not supported. Use `-k/--key` to point at a
different key file; there is no config file and no key environment variable.

## Bash completions

```console
$ aged --completions
/home/user/.local/share/bash-completion/completions/aged.bash
To use it in this shell:
  source /home/user/.local/share/bash-completion/completions/aged.bash
```

The path goes to stdout and the instructions go to stderr. The script is
written as `aged.bash` to the first `BASH_COMPLETION_USER_DIR` entry's
`completions` directory, otherwise under `$XDG_DATA_HOME`, or
`~/.local/share`, and any stale unsuffixed `aged` file is removed. The script
is static; run `make install-completions` (also run by `make install`) after
changing commands or options.

The generated script needs bash 4.4 or newer and bash-completion 2.18 or newer
for automatic loading. aged warns when `bash` is missing from `PATH`. macOS
ships bash 3.2 at `/bin/bash`; install a newer bash, for example with
`brew install bash`. zsh is not supported.

## Man page

```console
$ man aged
```

`make install` builds the page with Sphinx and installs it to
`$XDG_DATA_HOME/man/man1` (or `~/.local/share/man/man1`). If `man` cannot find
it, add that directory to `MANPATH`.

Installing the command from a package manager does not install the man page;
use `make install` from a clone, or build it with `make man`.

## Development

```console
make sync     # install dependencies
make hooks    # install the git hook that blocks secrets
make fmt      # format
make lint     # lint and apply safe fixes
make type     # type-check with ty
make test     # run the tests with coverage
make secrets  # scan the repository history for secrets
make check    # fmt-check, lint-check, type, test, and man, without editing
make build    # write the wheel and sdist to dist/
```

`make hooks` sets `core.hooksPath` to `.githooks`; run it once per clone. The
hook refuses commits when gitleaks is missing or older than 8.19. Commit with
`git commit --no-verify` to bypass it. CI runs `make secrets`, so a bypassed
secret is still caught before it reaches the default branch.

`make secrets` scans the repository history with gitleaks and needs `gitleaks`
on `PATH`.

Run one test with:

```console
uv run pytest tests/test_vault.py::test_round_trip
```

## License

GPL-2.0-only. See [LICENSE](LICENSE).

Copyright (C) 2026 8cylinder.

## Contributing and issues

Report issues at <https://github.com/8cylinder/aged/issues>.
