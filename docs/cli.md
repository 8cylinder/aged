# aged command reference

## SYNOPSIS

`aged` [*OPTIONS*] *COMMAND* [*ARGS*]...

## DESCRIPTION

`aged` keeps a file encrypted at rest while you work on the plain copy. It
wraps [age](https://age-encryption.org/) file encryption through
[pyrage](https://github.com/woodruffw/pyrage), so the `age` or `rage` command
does not need to be installed.

Encrypted files use the `.age` suffix. The default key is an age X25519 key at
`$XDG_CONFIG_HOME/aged/age.key`, or the platform equivalent. Create it with
`aged keygen`, or pass `--key` to use another key file.

## OPTIONS

```{eval-rst}
.. click:: aged.cli:aged
   :prog: aged
```

Every command also accepts `-h` or `--help` to print its help and exit.

## COMMANDS

```{eval-rst}
.. click:: aged.cli:keygen
   :prog: aged keygen
```

```{eval-rst}
.. click:: aged.cli:encrypt
   :prog: aged encrypt
```

```{eval-rst}
.. click:: aged.cli:decrypt
   :prog: aged decrypt
```

```{eval-rst}
.. click:: aged.cli:diff
   :prog: aged diff
```

```{eval-rst}
.. click:: aged.cli:view
   :prog: aged view
```

## EXIT STATUS

`0` on success. `1` when a command fails, when `diff` finds a difference, or
when a destination exists and `--force` was not given.

## FILES

*Key file*

The default key path is the file printed by `aged keygen` and shown in
`aged --help`. On Linux it is `~/.config/aged/age.key`; on macOS it is
`~/Library/Application Support/aged/age.key`. The key directory is created with
mode 0700 and the key file with mode 0600.

*Encrypted files*

`aged` creates and reads `FILE.age` for a plain file named `FILE`. `--force`
moves an existing destination to `FILE.bak` before writing.

*Bash completions*

`BASH_COMPLETION_USER_DIR`, then `XDG_DATA_HOME`, then `~/.local/share`,
followed by `bash-completion/completions/aged.bash`.

## ENVIRONMENT

`NO_COLOR`
: Disable color when `--color auto` is in effect.

`FORCE_COLOR`
: Force color when `--color auto` is in effect.

`TERM`
: `TERM=dumb` disables color when `--color auto` is in effect.

`BASH_COMPLETION_USER_DIR`
: Override the completion destination. The first non-empty colon-separated
  entry is used.

`XDG_DATA_HOME`
: Used for the completion path when `BASH_COMPLETION_USER_DIR` is unset.

`XDG_CONFIG_HOME`
: Used for the default key path on Linux.

`PAGER`
: Used by `aged view` when stdout is a terminal.

## NOTES

The generated bash completion script requires bash 4.4 or newer and uses
`compgen`, `compopt`, and `complete -o nosort`. Automatic loading by
bash-completion requires bash-completion 2.18 or newer. On macOS, `/bin/bash`
is 3.2; install a newer bash, for example with `brew install bash`. zsh is not
supported.

## SEE ALSO

`aged --help`, `man aged`, and the project page at
<https://github.com/8cylinder/aged>.
