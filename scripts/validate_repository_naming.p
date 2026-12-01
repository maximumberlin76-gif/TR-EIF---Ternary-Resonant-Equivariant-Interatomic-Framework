
"""Validate the repository naming contracts used by TR-EIF GitHub Actions.

Check controlled path whitespace, documentation volume/chapter sequences,
Python package and test-module identifiers, and GitHub workflow filenames.
The rules mirror the manual Repository Naming Validation workflow.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path


VOLUME_NAME = re.compile(r"volume_(\d{2})_[a-z0-9_]+")
DIRECTORY_NAME = re.compile(r"[a-z][a-z0-9_]*")
CHAPTER_NAME = re.compile(r"chapter_(\d{2})_[a-z0-9_]+\.md")
MARKDOWN_NAME = re.compile(r"[a-z][a-z0-9_]*\.md")
PYTHON_NAME = re.compile(r"[a-z][a-z0-9_]*\.py")
TEST_NAME = re.compile(r"test_[a-z0-9_]+\.py")
WORKFLOW_NAME = re.compile(r"[a-z][a-z0-9-]*\.ya?ml")


def _ignored(path: Path) -> bool:
    """Exclude runtime cache and Git metadata directories."""
    return any(part in {"__pycache__", ".git"} for part in path.parts)


def validate_repository(root: Path) -> list[str]:
    """Return the ordered naming-contract diagnostics for a repository root."""
    errors: list[str] = []

    def relative(path: Path) -> str:
        return path.relative_to(root).as_posix()

    for directory in ("docs", "src", "tests", ".github/workflows"):
        target = root / directory
        if not target.exists():
            continue
        for path in target.rglob("*"):
            if _ignored(path.relative_to(root)):
                continue
            if any(character.isspace() for character in relative(path)):
                errors.append(
                    f"{relative(path)}: repository-controlled paths "
                    "must not contain whitespace"
                )

    docs = root / "docs"
    if docs.exists():
        volumes: list[tuple[int, Path]] = []
        for path in sorted(docs.iterdir()):
            if path.is_dir():
                volume_match = VOLUME_NAME.fullmatch(path.name)
                if path.name.startswith("volume_"):
                    if volume_match is None:
                        errors.append(
                            f"{relative(path)}: volume directory must match volume_NN_name"
                        )
                    else:
                        volumes.append((int(volume_match.group(1)), path))
                elif DIRECTORY_NAME.fullmatch(path.name) is None:
                    errors.append(
                        f"{relative(path)}: documentation directory must use "
                        "lowercase snake_case"
                    )
            elif path.is_file() and path.name != "README.md":
                if path.suffix == ".md" and MARKDOWN_NAME.fullmatch(path.name) is None:
                    errors.append(
                        f"{relative(path)}: documentation filename must use "
                        "lowercase snake_case"
                    )

        numbers = tuple(number for number, _ in volumes)
        if numbers and numbers != tuple(range(1, len(volumes) + 1)):
            errors.append(
                "docs: volume numbering must be contiguous from 01; "
                f"found {numbers}"
            )

        for _, volume in volumes:
            chapter_numbers: list[int] = []
            for path in sorted(volume.glob("*.md")):
                match = CHAPTER_NAME.fullmatch(path.name)
                if match is None:
                    errors.append(
                        f"{relative(path)}: volume chapter filename must match "
                        "chapter_NN_name.md"
                    )
                else:
                    chapter_numbers.append(int(match.group(1)))
            if chapter_numbers:
                expected = list(range(1, len(chapter_numbers) + 1))
                if chapter_numbers != expected:
                    errors.append(
                        f"{relative(volume)}: chapter numbering must be "
                        f"contiguous from 01; found {tuple(chapter_numbers)}"
                    )

    source = root / "src/tr_eif"
    if source.exists():
        for path in source.rglob("*"):
            if _ignored(path.relative_to(root)):
                continue
            if path.is_dir() and DIRECTORY_NAME.fullmatch(path.name) is None:
                errors.append(
                    f"{relative(path)}: Python package directory must use "
                    "lowercase snake_case"
                )
            elif (
                path.is_file()
                and path.suffix == ".py"
                and path.name != "__init__.py"
                and PYTHON_NAME.fullmatch(path.name) is None
            ):
                errors.append(
                    f"{relative(path)}: Python module filename must use "
                    "lowercase snake_case"
                )

    tests = root / "tests"
    if tests.exists():
        for path in tests.rglob("*"):
            if _ignored(path.relative_to(root)):
                continue
            if path.is_dir() and DIRECTORY_NAME.fullmatch(path.name) is None:
                errors.append(
                    f"{relative(path)}: test directory must use lowercase snake_case"
                )
            elif (
                path.is_file()
                and path.suffix == ".py"
                and path.name != "__init__.py"
                and TEST_NAME.fullmatch(path.name) is None
            ):
                errors.append(
                    f"{relative(path)}: test module filename must match test_name.py"
                )

    workflows = root / ".github/workflows"
    if workflows.exists():
        for path in workflows.iterdir():
            if not path.is_file():
                continue
            if path.suffix in {".yml", ".yaml"} and WORKFLOW_NAME.fullmatch(path.name) is None:
                errors.append(
                    f"{relative(path)}: workflow filename must use lowercase kebab-case"
                )

    return errors


def main(argv: list[str] | None = None) -> int:
    """Print naming diagnostics and return the workflow-compatible exit code."""
    parser = argparse.ArgumentParser(description="Validate TR-EIF repository naming")
    parser.add_argument(
        "root",
        nargs="?",
        type=Path,
        default=Path("."),
        help="Repository root directory (default: current directory)",
    )
    root = parser.parse_args(argv).root.resolve()
    if not root.is_dir():
        parser.error(f"not a repository directory: {root}")

    errors = validate_repository(root)
    if errors:
        print("Repository naming validation failed:")
        for error in errors:
            print(f"- {error}")
        return 1
    print("Repository naming validation passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
