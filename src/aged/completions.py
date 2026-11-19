"""Generate and install a static bash completion script."""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import click

SCRIPT_SUFFIX = ".bash"
MIN_BASH = (4, 4)


@dataclass(frozen=True)
class _OptionInfo:
    names: tuple[str, ...]
    takes_value: bool
    kind: str
    choices: tuple[str, ...]
    nargs: int
    long: str | None


@dataclass(frozen=True)
class _PositionalInfo:
    kind: str
    choices: tuple[str, ...]
    nargs: int
    tuple_kinds: tuple[str, ...] = ()
    tuple_choices: tuple[tuple[str, ...], ...] = ()


@dataclass
class _Node:
    ident: int
    name: str
    options: list[_OptionInfo] = field(default_factory=list)
    positionals: list[_PositionalInfo] = field(default_factory=list)
    children: list[tuple[str, int]] = field(default_factory=list)
    is_group: bool = False


def _type_kind(param_type: object) -> str:
    if isinstance(param_type, click.Choice):
        return "choice"
    if isinstance(param_type, click.types.Tuple):
        return "tuple"
    if isinstance(param_type, click.Path):
        if param_type.file_okay is False:
            return "dir"
        return "file"
    if isinstance(param_type, click.File):
        return "file"
    return "none"


def _choices(param_type: object) -> tuple[str, ...]:
    if isinstance(param_type, click.Choice):
        return tuple(str(choice) for choice in param_type.choices)
    return ()


def _tuple_kinds(param_type: object) -> tuple[str, ...]:
    if isinstance(param_type, click.types.Tuple):
        return tuple(_type_kind(inner) for inner in param_type.types)
    return ()


def _tuple_choices(param_type: object) -> tuple[tuple[str, ...], ...]:
    if isinstance(param_type, click.types.Tuple):
        return tuple(_choices(inner) for inner in param_type.types)
    return ()


def _option_infos(command: click.Command) -> list[_OptionInfo]:
    infos: list[_OptionInfo] = []
    for param in command.params:
        if not isinstance(param, click.Option) or param.hidden:
            continue
        takes_value = not param.is_flag and not param.count
        kind = _type_kind(param.type) if takes_value else "none"
        choices = _choices(param.type)
        if kind == "tuple":
            kinds = _tuple_kinds(param.type)
            tuple_choices = _tuple_choices(param.type)
            kind = kinds[0] if kinds else "none"
            choices = tuple_choices[0] if tuple_choices else ()
        infos.append(
            _OptionInfo(
                names=(*param.opts, *param.secondary_opts),
                takes_value=takes_value,
                kind=kind,
                choices=choices,
                nargs=param.nargs if takes_value else 0,
                long=next(
                    (opt for opt in param.opts if opt.startswith("--")),
                    None,
                ),
            )
        )
    if command.add_help_option:
        names = command.context_settings.get("help_option_names", ["--help"])
        infos.append(
            _OptionInfo(
                names=tuple(str(name) for name in names),
                takes_value=False,
                kind="none",
                choices=(),
                nargs=0,
                long=None,
            )
        )
    return infos


def _positional_infos(command: click.Command) -> list[_PositionalInfo]:
    infos: list[_PositionalInfo] = []
    for param in command.params:
        if not isinstance(param, click.Argument):
            continue
        infos.append(
            _PositionalInfo(
                kind=_type_kind(param.type),
                choices=_choices(param.type),
                nargs=param.nargs,
                tuple_kinds=_tuple_kinds(param.type),
                tuple_choices=_tuple_choices(param.type),
            )
        )
    return infos


def _walk(group: click.Group, prog_name: str) -> dict[int, _Node]:
    nodes: dict[int, _Node] = {}
    counter = [0]

    def visit(command: click.Command, name: str, ident: int) -> None:
        node = _Node(
            ident=ident,
            name=name,
            options=_option_infos(command),
            positionals=_positional_infos(command),
            is_group=isinstance(command, click.Group),
        )
        nodes[ident] = node
        if not isinstance(command, click.Group):
            return
        for child_name, child in command.commands.items():
            if child.hidden:
                continue
            counter[0] += 1
            child_id = counter[0]
            node.children.append((child_name, child_id))
            visit(child, child_name, child_id)

    visit(group, prog_name, 0)
    return nodes


def _function_name(prog_name: str) -> str:
    sanitized = re.sub(r"[^A-Za-z0-9]+", "_", prog_name).strip("_").lower()
    return f"_{sanitized}_complete"


def _cmd_function(prog_name: str, ident: int) -> str:
    return f"{_function_name(prog_name)}_cmd_{ident}"


def _pos_function(prog_name: str, ident: int) -> str:
    return f"{_function_name(prog_name)}_cmd_{ident}_pos"


def _words(values: list[str]) -> str:
    return " ".join(shlex.quote(value) for value in values)


def _value_call(kind: str, choices: tuple[str, ...], value: str) -> list[str]:
    if kind == "choice":
        return [f"_aged_words {value} {_words(list(choices))}"]
    if kind == "file":
        return [f"_aged_file {value}"]
    if kind == "dir":
        return [f"_aged_dir {value}"]
    return []


def _slot_cases(
    positionals: list[_PositionalInfo],
) -> tuple[
    list[tuple[int, str, tuple[str, ...]]], tuple[str, tuple[str, ...]] | None
]:
    cases: list[tuple[int, str, tuple[str, ...]]] = []
    variadic: tuple[str, tuple[str, ...]] | None = None
    slot = 0
    for positional in positionals:
        kinds = (
            positional.tuple_kinds
            if positional.kind == "tuple" and positional.tuple_kinds
            else (positional.kind,)
        )
        choices = positional.tuple_choices or (positional.choices,) * len(kinds)
        if positional.nargs == -1:
            variadic = (kinds[0], choices[0])
            break
        count = max(positional.nargs, 1)
        for offset in range(count):
            index = offset % len(kinds)
            cases.append((slot, kinds[index], choices[index]))
            slot += 1
    return cases, variadic


def _emit_positional_function(
    lines: list[str],
    prog_name: str,
    node: _Node,
) -> None:
    function = _pos_function(prog_name, node.ident)
    lines.append(f"{function}() {{")
    lines.append('    local slot="$1"')
    lines.append('    local cur="${COMP_WORDS[COMP_CWORD]}"')
    lines.append('    case "$slot" in')
    cases, variadic = _slot_cases(node.positionals)
    for slot, kind, choices in cases:
        calls = _value_call(kind, choices, '"$cur"')
        if not calls:
            continue
        lines.append(f"        {slot})")
        lines.extend(f"            {call}" for call in calls)
        lines.append("            ;;")
    if variadic is not None:
        kind, choices = variadic
        calls = _value_call(kind, choices, '"$cur"')
        if calls:
            lines.append("        *)")
            lines.extend(f"            {call}" for call in calls)
            lines.append("            ;;")
    lines.append("    esac")
    lines.append("}")
    lines.append("")


def _emit_helpers(lines: list[str]) -> None:
    lines.extend([
        "_aged_words() {",
        '    local value="$1"',
        "    shift",
        '    COMPREPLY=( $(compgen -W "$*" -- "$value") )',
        "}",
        "",
        "_aged_file() {",
        '    local value="${1-}"',
        "    if declare -F _filedir >/dev/null 2>&1; then",
        '        local _aged_saved_cur="$cur"',
        '        cur="$value"',
        "        _filedir",
        '        cur="$_aged_saved_cur"',
        "    else",
        '        COMPREPLY=( $(compgen -f -- "$value") )',
        "    fi",
        "}",
        "",
        "_aged_dir() {",
        '    local value="${1-}"',
        "    if declare -F _filedir >/dev/null 2>&1; then",
        '        local _aged_saved_cur="$cur"',
        '        cur="$value"',
        "        _filedir -d",
        '        cur="$_aged_saved_cur"',
        "    else",
        '        COMPREPLY=( $(compgen -d -- "$value") )',
        "    fi",
        "}",
        "",
    ])


def _emit_command_function(
    lines: list[str],
    prog_name: str,
    node: _Node,
) -> None:
    function = _cmd_function(prog_name, node.ident)
    option_names: list[str] = []
    value_options: list[_OptionInfo] = []
    for option in node.options:
        option_names.extend(option.names)
        if option.takes_value:
            value_options.append(option)

    lines.append(f"{function}() {{")
    lines.append('    local base="${1:-1}"')
    lines.append('    local cur="${COMP_WORDS[COMP_CWORD]}"')
    lines.append('    local prev=""')
    lines.append("    if (( COMP_CWORD > 0 )); then")
    lines.append('        prev="${COMP_WORDS[COMP_CWORD-1]}"')
    lines.append("    fi")
    lines.append("    COMPREPLY=()")
    lines.append("")
    lines.append("    local i w after_dd=0 slot=0 skip=0")
    lines.append("    for ((i=base; i < COMP_CWORD; i++)); do")
    lines.append('        w="${COMP_WORDS[i]}"')
    lines.append("        if (( skip > 0 )); then")
    lines.append("            ((skip--))")
    lines.append("            continue")
    lines.append("        fi")
    lines.append('        if [[ $w == "--" ]]; then')
    lines.append("            after_dd=1")
    lines.append("            continue")
    lines.append("        fi")
    lines.append("        if (( after_dd )); then")
    lines.append("            ((slot++))")
    lines.append("            continue")
    lines.append("        fi")
    if value_options:
        lines.append('        case "$w" in')
        for option in value_options:
            if option.nargs <= 0:
                continue
            patterns = "|".join(option.names)
            lines.append(f"            {patterns})")
            lines.append(f"                ((skip+={option.nargs}))")
            lines.append("                continue")
            lines.append("                ;;")
            long_names = [
                name for name in option.names if name.startswith("--")
            ]
            for long_name in long_names:
                lines.append(f"            {long_name}=*) continue ;;")
        lines.append("            -*) continue ;;")
        lines.append("        esac")
    else:
        lines.append("        if [[ $w == -* ]]; then continue; fi")
    lines.append("        ((slot++))")
    lines.append("    done")
    lines.append("")

    if value_options:
        lines.append("    if (( ! after_dd )); then")
        lines.append('        case "$prev" in')
        for option in value_options:
            patterns = "|".join(option.names)
            calls = _value_call(option.kind, option.choices, '"$cur"')
            lines.append(f"            {patterns})")
            lines.extend(f"                {call}" for call in calls)
            lines.append("                return")
            lines.append("                ;;")
        lines.append("        esac")
        lines.append("    fi")
        lines.append("")

        lines.append("    if (( ! after_dd )) && [[ $cur == --*=* ]]; then")
        lines.append('        local name="${cur%%=*}"')
        lines.append('        local value="${cur#*=}"')
        lines.append('        case "$name" in')
        for option in value_options:
            if option.long is None:
                continue
            calls = _value_call(option.kind, option.choices, '"$value"')
            if not calls:
                continue
            lines.append(f"            {option.long})")
            lines.extend(f"                {call}" for call in calls)
            lines.append(
                "                compopt -o nospace 2>/dev/null || true"
            )
            lines.append("                return")
            lines.append("                ;;")
        lines.append("        esac")
        lines.append("    fi")
        lines.append("")

    lines.append("    if (( ! after_dd )) && [[ $cur == -* ]]; then")
    if option_names:
        lines.append(f'        _aged_words "$cur" {_words(option_names)}')
    lines.append("        return")
    lines.append("    fi")
    lines.append("")

    if node.children:
        child_names = [name for name, _ in node.children]
        lines.append(f'    _aged_words "$cur" {_words(child_names)}')
        if node.positionals:
            lines.append(f'    {_pos_function(prog_name, node.ident)} "$slot"')
        lines.append("    return")
    elif node.positionals:
        lines.append(f'    {_pos_function(prog_name, node.ident)} "$slot"')
    lines.append("}")
    lines.append("")


def _emit_router(
    lines: list[str],
    prog_name: str,
    nodes: dict[int, _Node],
    root_name: str,
) -> None:
    function = _function_name(prog_name)
    lines.append(f"{function}() {{")
    lines.append("    local i w cmd=0 start=1 skip=0")
    lines.append("    for ((i=1; i < COMP_CWORD; i++)); do")
    lines.append('        w="${COMP_WORDS[i]}"')
    lines.append("        if (( skip > 0 )); then")
    lines.append("            ((skip--))")
    lines.append("            continue")
    lines.append("        fi")
    dispatch: list[str] = []
    skip_patterns: list[tuple[str, int]] = []
    for node in nodes.values():
        for child_name, child_id in node.children:
            dispatch.append(f"            {node.ident}:{child_name})")
            dispatch.append(f"                cmd={child_id}")
            dispatch.append("                start=$((i + 1))")
            dispatch.append("                continue")
            dispatch.append("                ;;")
        if not node.is_group:
            continue
        for option in node.options:
            if not option.takes_value or option.nargs <= 0:
                continue
            for name in option.names:
                skip_patterns.append((f"{node.ident}:{name}", option.nargs))
    if dispatch:
        lines.append('        case "$cmd:$w" in')
        lines.extend(dispatch)
        lines.append("        esac")
    if skip_patterns:
        lines.append('        case "$cmd:$w" in')
        for pattern, count in skip_patterns:
            lines.append(f"            {pattern}) skip={count} ;;")
        lines.append("        esac")
    lines.append("    done")
    lines.append(f'    {_function_name(prog_name)}_cmd_"$cmd" "$start"')
    lines.append("}")
    lines.append("")
    lines.append(
        f"complete -o nosort -o bashdefault -o default -F "
        f"{function} {shlex.quote(root_name)}"
    )
    lines.append("")


def generate_bash(group: click.Group, prog_name: str, version: str) -> str:
    """Return the complete bash completion script."""
    nodes = _walk(group, prog_name)
    lines = [
        f"# bash completion for {prog_name} {version}",
        (
            "# Generated by "
            f"`{prog_name} --completions`; this file is "
            "overwritten on every run."
        ),
        "",
    ]
    _emit_helpers(lines)
    for node in nodes.values():
        if not node.is_group and node.positionals:
            _emit_positional_function(lines, prog_name, node)
    for node in nodes.values():
        _emit_command_function(lines, prog_name, node)
    _emit_router(lines, prog_name, nodes, prog_name)
    return "\n".join(lines)


def completion_dir() -> Path:
    """Return the directory that holds the completion script."""
    user_dir = os.environ.get("BASH_COMPLETION_USER_DIR", "")
    if user_dir:
        first = next(
            (part for part in user_dir.split(":") if part),
            "",
        )
        if first:
            return Path(first).expanduser() / "bash-completion" / "completions"
    data_home = os.environ.get("XDG_DATA_HOME", "")
    if data_home:
        return Path(data_home).expanduser() / "bash-completion" / "completions"
    return (
        Path("~/.local/share").expanduser() / "bash-completion" / "completions"
    )


def bash_version() -> tuple[int, int] | None:
    """Return the major and minor version of bash on PATH, if any."""
    bash = shutil.which("bash")
    if bash is None:
        return None
    script = 'printf "%s %s" "${BASH_VERSINFO[0]}" "${BASH_VERSINFO[1]}"'
    try:
        result = subprocess.run(
            [bash, "-c", script],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    parts = result.stdout.split()
    if len(parts) != 2:
        return (0, 0)
    try:
        return (int(parts[0]), int(parts[1]))
    except ValueError:
        return (0, 0)


def _warn_about_bash() -> None:
    found = bash_version()
    if found is None:
        click.echo(
            "warning: bash was not found; the completion file was still "
            "written.",
            err=True,
        )
        return
    if found < MIN_BASH:
        click.echo(
            f"warning: bash {found[0]}.{found[1]} is older than 4.4; the "
            "completion script needs bash >= 4.4 when it is sourced.",
            err=True,
        )


def _write_script(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, tmp_name = tempfile.mkstemp(
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
    )
    tmp = Path(tmp_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def install_bash_completion(
    group: click.Group, prog_name: str, version: str
) -> Path:
    """Write the script, print its path, and return the path."""
    path = completion_dir() / f"{prog_name}{SCRIPT_SUFFIX}"
    _write_script(path, generate_bash(group, prog_name, version))
    _warn_about_bash()
    click.echo(str(path))
    click.echo(
        f"To use it in this shell:\n  source {path}\n\n"
        "On macOS, /bin/bash is 3.2; install a newer bash (for example "
        "`brew install bash`). zsh is not supported.",
        err=True,
    )
    return path
