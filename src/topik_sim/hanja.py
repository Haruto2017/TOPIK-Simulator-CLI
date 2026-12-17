"""Sense-specific Korean mixed-script spellings, never inferred from translations."""
import json
import re
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=4)
def _read(files):
    forms = {}
    for path, _ in files:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError(f"Expected headword mapping in {path.name}")
        for word, form in data.items():
            if not word.strip() or not isinstance(form, str) or not re.search("[一-鿿豈-﫿]", form):
                raise ValueError(f"Invalid Hanja for {word} in {path.name}")
            forms[word] = form
    return forms


def load_hanja(library):
    root = Path(library).parent
    paths = [p for folder in (root / "hanja", root / "private/hanja")
             for p in sorted(folder.glob("*.json"))]
    return _read(tuple((p, p.stat().st_mtime_ns) for p in paths))


def attach_hanja(rows, library):
    forms = load_hanja(library)
    for row in rows:
        if row.get("ko") in forms:
            row["hanja"] = forms[row["ko"]]
    return rows
