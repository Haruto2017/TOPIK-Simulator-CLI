"""Optional vocabulary teaching notes, separate from the word and exam schemas."""
from __future__ import annotations

import json
import re
from pathlib import Path

TARGET = re.compile(r"\[([^\[\]]+)\]")


def validate(ko, entry):
    if not isinstance(ko, str) or not ko.strip() or not isinstance(entry, dict):
        raise ValueError(f"Invalid study note for {ko!r}")
    for key in ("example", "zh", "related", "contrast"):
        if not isinstance(entry.get(key), str) or not entry[key].strip():
            raise ValueError(f"{ko}: missing {key}")
    text = entry["example"]
    if text.count("[") != 1 or text.count("]") != 1 or not TARGET.search(text):
        raise ValueError(f"{ko}: mark exactly one target in brackets")
    if not re.search("[가-힣]", TARGET.search(text)[1]):
        raise ValueError(f"{ko}: expected Korean in the marked target")
    if not all(re.search("[一-鿿]", entry[field]) for field in ("zh", "contrast")):
        raise ValueError(f"{ko}: expected Chinese translation and comparison")
    if entry["related"] == ko:
        raise ValueError(f"{ko}: related word repeats the target")


def load_notes(library, words):
    root = Path(library).parent
    notes = {}
    for directory in (root / "study_notes", root / "private" / "study_notes"):
        for path in sorted(directory.glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError(f"Expected a mapping in {path.name}")
            for ko, entry in data.items():
                validate(ko, entry)
                if ko in words:
                    notes[ko] = entry
    return notes
