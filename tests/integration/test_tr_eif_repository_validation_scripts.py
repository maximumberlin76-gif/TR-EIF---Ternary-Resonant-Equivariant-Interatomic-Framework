
"""Integration checks for independently executable TR-EIF repository validators.

Validate the documented Markdown and repository naming contracts through the
committed scripts, including direct API and process exit behavior. All fixtures
use disposable directories; no repository files are changed by these tests.
"""

from __future__ import annotations

from pathlib import Path
import runpy
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
MARKDOWN_SCRIPT = SCRIPTS / "validate_markdown.py"
NAMING_SCRIPT = SCRIPTS / "validate_repository_naming.py"


def _module(script: Path) -> dict[str, object]:
    assert script.is_file(), f"Missing validator: {script.relative_to(ROOT)}"
    return runpy.run_path(str(script), run_name="_validation_test_import_")


def _run(script: Path, target: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(script), str(target)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )


def _put(root: Path, name: str, content: str = "# Test\n") -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def test_validator_entry_points_and_nonmutating_reads(tmp_path):
    markdown = _module(MARKDOWN_SCRIPT)
    naming = _module(NAMING_SCRIPT)
    assert callable(markdown["validate_repository"])
    assert callable(markdown["validate_file"])
    assert callable(naming["validate_repository"])
    _put(tmp_path, "docs/guide.md")
    before = tuple((path.relative_to(tmp_path), path.read_bytes())
                   for path in sorted(tmp_path.rglob("*.md")))
    assert markdown["validate_repository"](tmp_path) == (1, [])
    assert naming["validate_repository"](tmp_path) == []
    after = tuple((path.relative_to(tmp_path), path.read_bytes())
                  for path in sorted(tmp_path.rglob("*.md")))
    assert after == before


def test_markdown_validator_accepts_complete_contract(tmp_path):
    _put(tmp_path, "README.md", "# Test\n\n- -1/0/1\n- {-1, 0, 1}\n")
    _put(tmp_path, "docs/guide.md", "# Guide\n\n```\nraw fenced content\n```\n")
    checked, errors = _module(MARKDOWN_SCRIPT)["validate_repository"](tmp_path)
    assert checked == 2
    assert errors == []
    result = _run(MARKDOWN_SCRIPT, tmp_path)
    assert result.returncode == 0
    assert result.stdout.strip() == "Markdown validation passed: 2 files checked."
    assert result.stderr == ""


@pytest.mark.parametrize("body,diagnostic", (
    ("", "file is empty"),
    ("No heading\n", "first non-empty line must be a level-1 heading"),
    ("# Heading \n", "trailing whitespace"),
    ("# Heading\n```python\n", "fenced blocks must use bare triple backticks"),
    ("# Heading\n```\nunclosed\n", "unclosed fenced block"),
    ("# Heading\n:::writing\n", "service writing marker is forbidden"),
    ("# Heading\n\\alpha\n", "raw LaTeX is forbidden"),
    ("# Heading\n$$x$$\n", "raw LaTeX is forbidden"),
    ("# Heading\nFIXME\n", "placeholder marker is forbidden"),
    ("# Heading\n-1/0/+1\n", "balanced ternary kernel must use -1/0/1"),
    ("# Heading\n{-1, 0, +1}\n", "balanced ternary set must use {-1, 0, 1}"),
))
def test_markdown_validator_rejects_declared_violations(tmp_path, body, diagnostic):
    path = _put(tmp_path, "docs/guide.md", body)
    errors = _module(MARKDOWN_SCRIPT)["validate_file"](path, tmp_path)
    assert any(diagnostic in message for message in errors)
    checked, aggregate = _module(MARKDOWN_SCRIPT)["validate_repository"](tmp_path)
    assert checked == 1
    assert aggregate == errors


def test_markdown_validator_reports_invalid_utf8(tmp_path):
    path = tmp_path / "README.md"
    path.write_bytes(b"# Heading\n\xff")
    errors = _module(MARKDOWN_SCRIPT)["validate_file"](path, tmp_path)
    assert len(errors) == 1
    assert "invalid UTF-8" in errors[0]


def test_markdown_validator_reports_no_files_and_process_failure(tmp_path):
    checked, errors = _module(MARKDOWN_SCRIPT)["validate_repository"](tmp_path)
    assert checked == 0
    assert errors == ["no Markdown files found"]
    result = _run(MARKDOWN_SCRIPT, tmp_path)
    assert result.returncode == 1
    assert "no Markdown files found" in result.stdout


def test_naming_validator_accepts_regular_layout(tmp_path):
    _put(tmp_path, "docs/volume_01_foundations/chapter_01_start.md")
    _put(tmp_path, "docs/volume_01_foundations/chapter_02_formal.md")
    _put(tmp_path, "docs/volume_02_execution/chapter_01_runtime.md")
    _put(tmp_path, "docs/README.md")
    _put(tmp_path, "src/tr_eif/resonance/phase_model.py", "x = 1\n")
    _put(tmp_path, "tests/integration/test_phase_model.py", "def test_x(): pass\n")
    _put(tmp_path, ".github/workflows/python-tests.yml", "name: CI\n")
    assert _module(NAMING_SCRIPT)["validate_repository"](tmp_path) == []
    result = _run(NAMING_SCRIPT, tmp_path)
    assert result.returncode == 0
    assert result.stdout.strip() == "Repository naming validation passed."
    assert result.stderr == ""


@pytest.mark.parametrize("file_name,expected", (
    ("docs/Bad_name.md", "documentation filename must use lowercase snake_case"),
    ("docs/volume_02_execution/chapter_01_start.md", "volume numbering must be contiguous"),
    ("docs/volume_01_execution/chapter_02_gap.md", "chapter numbering must be contiguous"),
    ("src/tr_eif/resonance/PhaseModel.py", "Python module filename must use lowercase snake_case"),
    ("tests/integration/phase_test.py", "test module filename must match test_name.py"),
    (".github/workflows/Bad_Name.yml", "workflow filename must use lowercase kebab-case"),
    ("docs/name with space.md", "repository-controlled paths must not contain whitespace"),
))
def test_naming_validator_rejects_declared_violations(tmp_path, file_name, expected):
    _put(tmp_path, file_name)
    errors = _module(NAMING_SCRIPT)["validate_repository"](tmp_path)
    assert any(expected in message for message in errors)


def test_naming_validator_ignores_cache_and_git_metadata(tmp_path):
    _put(tmp_path, "src/tr_eif/__pycache__/Bad File.py", "x = 1\n")
    _put(tmp_path, "tests/.git/Bad File.py", "x = 1\n")
    assert _module(NAMING_SCRIPT)["validate_repository"](tmp_path) == []


def test_naming_validator_process_failure_is_explicit(tmp_path):
    _put(tmp_path, "tests/integration/wrong_name.py", "x = 1\n")
    result = _run(NAMING_SCRIPT, tmp_path)
    assert result.returncode == 1
    assert "Repository naming validation failed:" in result.stdout
    assert "test module filename must match test_name.py" in result.stdout
