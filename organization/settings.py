"""Read one of an organization's small settings files.

These files are written by people (or by Claude during setup), so this is
where mistakes get caught: a misspelled key or a broken file stops here with a
message that names the file, instead of quietly matching nothing later.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Callable, Dict, Set, Tuple, TypeVar

T = TypeVar("T")

# Every settings file may carry a "notes" key for the people who edit it.
NOTES = "notes"


def read(path: Path, allowed: Set[str]) -> Dict[str, object]:
    """The file's settings, minus its notes. Any key not in `allowed` is an error."""
    try:
        content = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"{path} is not valid JSON: {error}") from error
    if not isinstance(content, dict):
        raise ValueError(f"{path} must hold one JSON object, in curly braces")
    unknown = set(content) - allowed - {NOTES}
    if unknown:
        raise ValueError(f"{path} has keys this program does not know: {sorted(unknown)}. "
                         f"It knows: {sorted(allowed)}")
    return {key: value for key, value in content.items() if key != NOTES}


def load(path: Path, allowed: Set[str], build: Callable[[Dict[str, object]], T]) -> T:
    """Read a settings file and build its settings. Any problem is reported with the file's name."""
    content = read(path, allowed)
    try:
        return build(content)
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from error


def text_list(content: Dict[str, object], key: str) -> Tuple[str, ...]:
    """A setting that should be a list of words. Missing means an empty list."""
    value = content.get(key, [])
    if not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value):
        raise ValueError(f'"{key}" must be a list of words in square brackets, such as ["park", "garden"]')
    return tuple(item.strip() for item in value)
