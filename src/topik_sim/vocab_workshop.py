"""Short contextual homework. Choice scores are independent of spaced recall."""
from __future__ import annotations

import json
import random
import re
import unicodedata
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import time
from uuid import uuid4

FOCUS = ("numbers", "counters", "colors")


def scenes(library):
    result = {}
    for path in sorted((Path(library).parent / "vocab_scenes").glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("id") != path.stem or path.stem in (*FOCUS, "corrections"):
            raise ValueError(f"Invalid scene ID in {path.name}")
        if not all(isinstance(data.get(k), str) and data[k].strip() for k in ("title", "ko", "intro")):
            raise ValueError(f"Incomplete scene in {path.name}")
        if not isinstance(data.get("board"), list) or not all(isinstance(t, str) for t in data["board"]):
            raise ValueError(f"Invalid board in {path.name}")
        if not isinstance(data.get("steps"), list) or not data["steps"]:
            raise ValueError(f"No exercises in {path.name}")
        for step in data["steps"]:
            if not isinstance(step, dict) or not all(isinstance(step.get(k), str) and step[k].strip()
                                                    for k in ("ko", "prompt", "zh", "tip")):
                raise ValueError(f"Missing exercise fields in {path.name}")
            variants = step.get("alternatives", {})
            if not isinstance(variants, dict) or not all(
                    _normalize(a) and isinstance(note, str) and note.strip() for a, note in variants.items()):
                raise ValueError(f"Invalid alternatives in {path.name}")
            options = step.get("options")
            if (step["prompt"].count("____") != 1 or not isinstance(options, list)
                    or not all(isinstance(o, str) and o.strip() for o in options)
                    or len(options) != 4 or len(set(options)) != 4):
                raise ValueError(f"Invalid choices or blank for {step['ko']}")
            if len({_normalize(a) for a in [*variants, *options]}) != len(variants) + 4:
                raise ValueError(f"Overlapping alternatives for {step['ko']}")
        result[path.stem] = data
    return result


def _save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as f:
        temp = Path(f.name)
        try:
            json.dump(data, f, ensure_ascii=False)
            f.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def _prepare(step, topic, board, rng):
    question = dict(step, source=topic, board=board, answer=step["options"][0])
    question["options"] = rng.sample(step["options"], 4)
    return question


def _sentence(q):
    return q["prompt"].replace("____", q["answer"])


def _tiles(q, rng):
    words = _sentence(q).split()
    width = max(1, (len(words) + 8) // 9)
    chunks = [" ".join(words[i:i+width]) for i in range(0, len(words), width)]
    shuffled = rng.sample(chunks, len(chunks))
    if shuffled == chunks:
        shuffled = chunks[1:] + chunks[:1]
    return shuffled


def _view(run):
    if not run:
        return None
    question = run["questions"][run["index"]]
    keys = ["prompt", "swatch", "objects", "board", "source"]
    if run["mode"] == "rebuild":
        keys = ["tiles", "board", "source"]
    elif question.get("given"):
        keys.append("given")
    elif run["topic"] != "corrections" and run["mode"] != "write":
        keys.append("options")
    return {"token": run["token"], "topic": run["topic"], "mode": run["mode"], "index": run["index"],
            "count": len(run["questions"]), "hits": run["hits"],
            "remaining": max(0, run["deadline"] - time()) if run["deadline"] else None,
            "item": {k: question[k] for k in keys if k in question}}


def _begin(catalog, pending, body):
    from .vocab_focus import generate

    topic = body.get("topic")
    seconds = body.get("seconds", 0)
    if not isinstance(topic, str) or type(seconds) is not int or seconds not in (0, 60, 180, 300):
        raise ValueError("Invalid practice settings.")
    mode = body.get("mode", "choose")
    if mode not in ("choose", "write", "rephrase", "rebuild") or (mode != "choose" and topic not in catalog):
        raise ValueError("Choose a valid exercise for this scene.")
    rng = random.Random()
    if topic in FOCUS:
        steps = generate(topic, 60 if seconds else 15, rng)
        questions = [_prepare(step, topic, [], rng) for step in steps]
    elif seconds:
        raise ValueError("Only focus drills use the clock.")
    elif topic in catalog:
        scene = catalog[topic]
        questions = [_prepare(step, topic, scene["board"], rng) for step in scene["steps"]]
    elif topic == "corrections" and pending:
        questions = rng.sample(list(pending.values()), min(15, len(pending)))
    else:
        raise ValueError("No exercises available for this topic.")
    if mode == "rephrase":
        questions = [q for q in questions if q.get("alternatives")]
        if not questions:
            raise ValueError("No alternate expressions for this scene.")
        for q in questions:
            q["given"] = q["answer"]
        rng.shuffle(questions)
    if mode == "rebuild":
        for q in questions:
            q["tiles"] = _tiles(q, rng)
    return {"token": uuid4().hex, "topic": topic, "mode": mode, "questions": questions, "hits": 0,
            "index": 0, "seconds": seconds, "deadline": time() + seconds if seconds else None}


def _normalize(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFC", text)).rstrip(".!?。！？")


def _grade(run, pending, value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Choose an answer or skip.")
    q = run["questions"][run["index"]]
    variants = q.get("alternatives", {})
    typed = _normalize(value)
    if q.get("given") and typed == _normalize(q["given"]):
        return {"retry": True}
    accepted = list(variants) if q.get("given") else [q["answer"], *variants]
    matched = next((a for a in accepted if _normalize(a) == typed), None)
    if run["mode"] == "rebuild":
        matched = q["answer"] if typed == _normalize(_sentence(q)) else None
    correct = matched is not None
    shown = matched or accepted[0]
    key = json.dumps([q.get(k) for k in ("source", "prompt", "swatch", "objects", "answer")],
                     ensure_ascii=False, sort_keys=True)
    if q.get("given"):
        key = "rephrase:" + key
    if not correct:
        pending[key] = q
    elif run["topic"] == "corrections":
        pending.pop(key, None)
    run["hits"] += int(correct)
    run["index"] += 1
    run["token"] = uuid4().hex
    return {"correct": correct, "answer": shown, "original": q["answer"],
            "alternatives": variants, "zh": q["zh"], "tip": q["tip"],
            "ko": q["ko"], "sentence": q["prompt"].replace("____", shown)}


def handle(directory, library, action, body):
    path = Path(directory) / "vocab_workshop.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"pending": {}, "history": []}
    run, pending = data.get("active"), data["pending"]
    if not action:
        catalog = [{**{k: s[k] for k in ("id", "title", "ko", "intro", "board")},
                    "rephrases": sum(bool(q.get("alternatives")) for q in s["steps"]),
                    "count": len(s["steps"]), "words": sorted({q["ko"] for q in s["steps"]})}
                   for s in scenes(library).values()]
        return {"scenes": catalog, "active": _view(run), "pending": len(pending), "history": data["history"]}
    if action == "start":
        if run:
            raise ValueError("Finish your open practice first.")
        data["active"] = _begin(scenes(library), pending, body)
        _save(path, data)
        return _view(data["active"])
    if not run or action not in ("answer", "finish") or body.get("token") != run["token"]:
        raise ValueError("Practice changed. Reopen the workshop to continue.")
    expired = bool(run["deadline"] and time() >= run["deadline"])
    result = {}
    if action == "answer" and not expired:
        feedback = _grade(run, pending, body.get("value"))
        if feedback.get("retry"):
            return feedback
        result["feedback"] = feedback
    if action == "finish" or expired or run["index"] == len(run["questions"]):
        data.pop("active")
        attempted = run["questions"][:run["index"]]
        summary = {"topic": run["topic"], "mode": run["mode"], "hits": run["hits"], "total": run["index"],
                   "seconds": run["seconds"], "at": int(time()), "pending": len(pending),
                   "words": list(dict.fromkeys(q["ko"] for q in attempted if q["ko"]))}
        if attempted:
            data["history"] = [summary, *data["history"][:49]]
        result["summary"] = summary
    else:
        result.update(_view(run))
    _save(path, data)
    return result
