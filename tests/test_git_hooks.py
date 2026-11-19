"""Tests for the gitleaks pre-commit hook."""

from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / ".githooks" / "pre-commit"


def _run(tmp_path: Path, path: Path) -> subprocess.CompletedProcess[str]:
    log = tmp_path / "gitleaks.log"
    environment = {
        **os.environ,
        "PATH": f"{path}:/usr/bin:/bin",
        "GITLEAKS_LOG": str(log),
    }
    result = subprocess.run(
        ["bash", str(HOOK)],
        capture_output=True,
        text=True,
        check=False,
        env=environment,
    )
    return result


def _stub(
    tmp_path: Path,
    version: str = "8.30.1",
    exit_code: int = 0,
) -> Path:
    binary_dir = tmp_path / "bin"
    binary_dir.mkdir(exist_ok=True)
    stub = binary_dir / "gitleaks"
    stub.write_text(
        "#!/usr/bin/env bash\n"
        'if [ "${1-}" = "version" ]; then\n'
        f'    echo "{version}"\n'
        "    exit 0\n"
        "fi\n"
        'printf "%s\\n" "$*" >> "$GITLEAKS_LOG"\n'
        f"exit {exit_code}\n",
        encoding="utf-8",
    )
    stub.chmod(stub.stat().st_mode | stat.S_IXUSR)
    return binary_dir


def test_hook_parses() -> None:
    result = subprocess.run(
        ["bash", "-n", str(HOOK)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_hook_is_executable() -> None:
    assert os.access(HOOK, os.X_OK)


def test_missing_gitleaks(tmp_path: Path) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    result = _run(tmp_path, empty)
    assert result.returncode == 1
    assert "gitleaks is not installed" in result.stderr
    assert "gitleaks#installing" in result.stderr


def test_old_gitleaks(tmp_path: Path) -> None:
    result = _run(tmp_path, _stub(tmp_path, version="8.16.0"))
    assert result.returncode == 1
    assert "8.19" in result.stderr
    assert "found: 8.16.0 at" in result.stderr


def test_version_prefix_is_stripped(tmp_path: Path) -> None:
    result = _run(tmp_path, _stub(tmp_path, version="v8.30.1"))
    assert result.returncode == 0


def test_successful_scan_records_arguments(tmp_path: Path) -> None:
    result = _run(tmp_path, _stub(tmp_path))
    assert result.returncode == 0
    log = (tmp_path / "gitleaks.log").read_text("utf-8")
    assert log.strip() == "git --staged --redact --no-banner --verbose"


def test_failing_scan_propagates(tmp_path: Path) -> None:
    result = _run(tmp_path, _stub(tmp_path, exit_code=1))
    assert result.returncode == 1


def test_unparseable_version_checks_git_support(tmp_path: Path) -> None:
    result = _run(
        tmp_path,
        _stub(tmp_path, version="Version is set by build process"),
    )
    assert result.returncode == 0
    assert "integer expected" not in result.stderr
    log = (tmp_path / "gitleaks.log").read_text("utf-8")
    assert "git --help" in log
    assert "git --staged --redact --no-banner --verbose" in log


def test_unparseable_version_without_git_support(tmp_path: Path) -> None:
    result = _run(
        tmp_path,
        _stub(
            tmp_path,
            version="version is set by build process",
            exit_code=1,
        ),
    )
    assert result.returncode == 1
    assert "integer expected" not in result.stderr
    assert "8.19" in result.stderr
    assert "found: version is set by build process at" in result.stderr
    assert "found: ersion" not in result.stderr
    assert "command -v -a gitleaks" in result.stderr
    assert "gitleaks#installing" in result.stderr


def test_empty_version_checks_git_support(tmp_path: Path) -> None:
    result = _run(tmp_path, _stub(tmp_path, version=""))
    assert result.returncode == 0
    log = (tmp_path / "gitleaks.log").read_text("utf-8")
    assert "git --help" in log
