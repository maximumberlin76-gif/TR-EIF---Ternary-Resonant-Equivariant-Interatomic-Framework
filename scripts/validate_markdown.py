
"""Validate the repository Markdown contract used by TR-EIF GitHub Actions.

The checks match the committed Markdown Validation workflow: UTF-8 content,
first heading, whitespace, bare fenced blocks, service markers, raw LaTeX,
editorial placeholders, and canonical balanced-ternary spelling.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path


LATEX_COMMAND = re.compile(r"\\[A-Za-z]+")
EDITORIAL_PLACEHOLDER = re.compile(r"\b(?:TODO|FIXME|TBD|PLACEHOLDER)\b")
TERNARY_KERNEL_WITH_PLUS = re.compile(r"-1\s*/\s*0\s*/\s*\+1")
TERNARY_SET_WITH_PLUS = re.compile(r"\{-1\s*,\s*0\s*,\s*\+1\}")


def validate_file(path: Path, root: Path) -> list[str]:
    """Return deterministic, location-aware diagnostics for one Markdown file."""
    relative = path.relative_to(root).as_posix()
    try:
        content = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        return [f"{relative}: invalid UTF-8: {error}"]
    except OSError as error:
        return [f"{relative}: cannot read file: {error}"]

    if not content.strip():
        return [f"{relative}: file is empty"]

    errors: list[str] = []
    lines = content.splitlines()
    first_content = next((line for line in lines if line.strip()), "")
    if not first_content.startswith("# "):
        errors.append(f"{relative}: first non-empty line must be a level-1 heading")

    in_fence = False
    for line_number, line in enumerate(lines, start=1):
        prefix = f"{relative}:{line_number}: "

        if line.rstrip() != line:
            errors.append(prefix + "trailing whitespace")

        if line.startswith("```"):
            if line != "```":
                errors.append(prefix + "fenced blocks must use bare triple backticks")
            else:
                in_fence = not in_fence
            continue

        if in_fence:
            continue

        if ":::writing" in line:
            errors.append(prefix + "service writing marker is forbidden")
        if LATEX_COMMAND.search(line) or "$$" in line:
            errors.append(prefix + "raw LaTeX is forbidden")
        if EDITORIAL_PLACEHOLDER.search(line):
            errors.append(prefix + "placeholder marker is forbidden")
        if TERNARY_KERNEL_WITH_PLUS.search(line):
            errors.append(prefix + "balanced ternary kernel must use -1/0/1")
        if TERNARY_SET_WITH_PLUS.search(line):
            errors.append(prefix + "balanced ternary set must use {-1, 0, 1}")

    if in_fence:
        errors.append(f"{relative}: unclosed fenced block")

    return errors


def validate_repository(root: Path) -> tuple[int, list[str]]:
    """Validate all Markdown files using the same scope as GitHub Actions."""
    if not root.is_dir():
        return 0, [f"{root}: repository root must be an existing directory"]

    markdown_files = tuple(sorted(root.rglob("*.md")))
    if not markdown_files:
        return 0, ["no Markdown files found"]

    errors: list[str] = []
    for path in markdown_files:
        errors.extend(validate_file(path, root))
    return len(markdown_files), errors


def main(argv: list[str] | None = None) -> int:
    """Run validation, print findings, and return a process-compatible status."""
    parser = argparse.ArgumentParser(description="Validate TR-EIF Markdown contracts")
    parser.add_argument(
        "root",
        nargs="?",
        default=".",
        type=Path,
        help="Repository root directory (default: current directory)",
    )
    arguments = parser.parse_args(argv)
    root = arguments.root.resolve()
    checked, errors = validate_repository(root)

    if errors:
        print("Markdown validation failed:")
        for error in errors:
            print(f"- {error}")
        return 1

    print(f"Markdown validation passed: {checked} files checked.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
