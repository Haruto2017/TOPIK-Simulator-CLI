"""Guided web batches. A saved cursor and its first recall grade share one write."""
from __future__ import annotations

import random

from . import vocab_progress as vp, vocab_srs as srs
from .pos import word_class
from .study_notes import TARGET, load_notes

MAX_ROUNDS = 6


def _choices(card, candidates, note, phase, rng):
    ko, en = card["answer"], vp.prompt_gloss(card["srs_en"])
    recognize = phase == "recognize"
    prompt = ko if recognize else en
    answer = en if recognize else ko
    if not recognize and note.get("example"):
        masked = TARGET.sub("____", note["example"])
        if ko not in masked:
            prompt = masked
    options = [answer]
    used = {en.casefold()}
    for other, gloss in candidates:
        if other == ko or gloss.casefold() in used or (recognize and ko in gloss):
            continue
        used.add(gloss.casefold())
        options.append(gloss if recognize else other)
        if len(options) == 4:
            break
    if len(options) < 2:
        # A tiny standalone library cannot supply meaningful distractors.
        return dict(card, show=en, kind="write")
    rng.shuffle(options)
    return {"show": prompt, "answer": ko, "accept": [str(options.index(answer) + 1)],
            "options": options, "speech": ko, "reveal": answer, "meaning": card["meaning"]}


def create(cards, library, words, meta, seed=None):
    rng = random.Random(seed)
    notes = load_notes(library, words)
    pool = [(ko, vp.prompt_gloss(en)) for ko, en in words.items()]
    kinds = {k: word_class(k, en) for k, en in pool}
    rounds = {"recognize": [], "context": [], "recall": cards}
    for card in cards:
        ko = card["answer"]
        note = notes.get(ko, {})
        # Prefer plausible distractors, without turning a related synonym into a trap.
        choices = [(k, en) for k, en in pool if k != note.get("related")]
        rng.shuffle(choices)
        choices.sort(key=lambda pair: kinds[pair[0]] != kinds.get(ko))
        for phase in ("recognize", "context"):
            rounds[phase].append(_choices(card, choices, note, phase, rng))
    order = ["recognize", "context", "recall"] if meta["task"] == "learn" else ["recall", "recognize", "context"]
    if any("options" not in item for phase in ("recognize", "context") for item in rounds[phase]):
        order = ["recall"]
    preview = meta.pop("preview", [])
    for row in preview:
        row["support"] = notes.get(row["ko"])
    lesson = {"id": cards[0]["run"], "preview": preview, "scores": {}, "meta": dict(meta, guided=True), "order": order,
              "rounds": rounds, "streak": {c["answer"]: 0 for c in cards},
              "notes": {c["answer"]: notes[c["answer"]] for c in cards if c["answer"] in notes},
              "round": 0, "first": {}, "revision": 0}
    _advance(lesson, rng)
    return lesson, preview


def _advance(lesson, rng):
    number = lesson["round"] + 1
    if number <= len(lesson["order"]):
        phase = lesson["order"][number - 1]
        batch = list(lesson["rounds"][phase])
    else:
        phase = "retry"
        batch = [c for c in lesson["rounds"]["recall"] if lesson["streak"][c["answer"]] < 2]
    if not batch or number > MAX_ROUNDS:
        return False
    rng.shuffle(batch)
    if len(batch) > 1 and lesson.get("items") and lesson["items"][-1]["answer"] == batch[0]["answer"]:
        batch.append(batch.pop(0))
    lesson.update(items=batch, index=0, hits=0, round=number)
    lesson["meta"]["phase"] = phase
    return True


def snapshot(lesson):
    if lesson:
        return {"phase": lesson["meta"]["phase"], "round": lesson["round"], "done": lesson["index"],
                "count": len(lesson["items"]), "words": len(lesson["streak"])}


def save_start(directory, lesson):
    with vp._lock:
        deck = srs.load_deck(directory, strict=True)
        if deck.get("lesson"):
            raise ValueError("Resume or end the unfinished batch in Vocabulary first.")
        deck["lesson"] = lesson
        srs.save_deck(deck, directory)


def discard(directory):
    with vp._lock:
        deck = srs.load_deck(directory, strict=True)
        if deck.pop("lesson", None):
            srs.save_deck(deck, directory)


def grade(directory, previous, correct, response):
    """Ignore choice scores for scheduling and require two consecutive typed successes."""
    with vp._lock:
        deck = srs.load_deck(directory, strict=True)
        lesson = deck.get("lesson")
        if not lesson or (lesson["id"], lesson["revision"]) != (previous["id"], previous["revision"]):
            raise ValueError("This batch changed. Resume it from Vocabulary.")
        item = lesson["items"][lesson["index"]]
        ko = item["answer"]
        phase = lesson["meta"]["phase"]
        now = srs.utc_now()
        response["support"] = lesson["notes"].get(ko)
        score = lesson.setdefault("scores", {}).setdefault(phase, {"hits": 0, "total": 0})
        score["total"] += 1
        score["hits"] += int(correct)
        lesson.pop("preview", None)
        if item.get("options"):
            response["correct_option"] = int(item["accept"][0])
        else:
            lesson["streak"][ko] = lesson["streak"][ko] + 1 if correct else 0
            if phase == "recall":
                lesson["first"][ko] = correct
                previous_stage = vp.stage(deck, ko)
                vp.record_answer(deck, item, ko, correct, item["task"], now)
                response.update(previous_stage=previous_stage, stage=vp.stage(deck, ko),
                                next_due=deck["cards"].get(ko, {}).get("due"))
            elif not correct and deck["practice"][ko]["correct"]:
                # A later failure shortens the interval, never adds another scored attempt.
                deck["practice"][ko]["correct"] = False
                previous_stage = vp.stage(deck, ko)
                card = deck["cards"].get(ko)
                if card:
                    reps = card["reps"]
                    srs.record(deck, ko, item["srs_en"], False, now)
                    card["reps"] = reps
                    response.update(previous_stage=previous_stage, stage=1, next_due=card["due"])
            entry = deck["practice"][ko]
            entry["last"] = now.isoformat()
            response["streak"] = lesson["streak"][ko]
            if phase == "recall":
                entry["days"][now.date().isoformat()]["reinforced"] = False
            elif response["streak"] >= 2:
                # Credit the date of the scored attempt if a batch crosses midnight.
                scored_day = max(entry["days"])
                entry["days"][scored_day]["reinforced"] = True
        lesson["revision"] += 1
        lesson["index"] += 1
        lesson["hits"] += int(correct)
        response["finished"] = False
        if lesson["index"] == len(lesson["items"]):
            if _advance(lesson, random):
                response["next_round"] = {"round": lesson["round"], "count": len(lesson["items"]),
                                          "phase": lesson["meta"]["phase"]}
            else:
                deck.pop("lesson")
                response["finished"] = True
                first = lesson["first"]
                unresolved = [k for k, streak in lesson["streak"].items() if streak < 2]
                response["summary"] = {
                    "total": len(first), "hits": sum(first.values()), "rounds": lesson["round"],
                    "scores": lesson["scores"],
                    "missed": [k for k, ok in first.items() if not ok], "unresolved": unresolved,
                    "cleared": not unresolved, "answered_today": vp.today_count(deck, now, lesson["meta"].get("goal_date"))}
        srs.save_deck(deck, directory)
        return lesson
