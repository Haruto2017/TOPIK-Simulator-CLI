"""First-pass vocabulary evidence shared by the shell and web drills."""
from __future__ import annotations

import random
import re
from datetime import datetime, timedelta
from threading import Lock
from uuid import uuid4

from . import vocab_srs as srs
from .hanja import attach_hanja

_lock = Lock()
LABELS = {"practice": "Selected words", "due": "Due words", "learn": "New words", "review": "Vocabulary review", "weak": "Weak words", "test": "Vocabulary checkpoint"}


def _seen(deck, words):
    return words.keys() & (deck.get("cards", {}).keys() | deck.get("practice", {}).keys())


def _weak(deck, seen):
    cards = deck.get("cards", {})
    practice = deck.get("practice", {})
    missed = [k for k in seen if practice.get(k, {}).get("correct", cards.get(k, {}).get("last_result")) is False]
    return sorted(missed, key=lambda k: (k not in practice, -cards.get(k, {}).get("lapses", 0), k))


def _last(deck, ko):
    entry = deck.get("practice", {}).get(ko)
    if entry:
        return datetime.fromisoformat(entry["last"])
    # Older decks store the next due time and interval but no event log.
    card = deck["cards"][ko]
    due = srs._due_at(card)
    if due:
        return due - timedelta(days=srs.BOX_INTERVALS_DAYS.get(card.get("box"), 1))


def _eligible(deck, seen, now):
    cutoff = now - timedelta(days=1)
    return [k for k in sorted(seen) if (_last(deck, k) or cutoff) <= cutoff]


def prompt_gloss(en):
    """Hide Korean usage examples until the answer is revealed."""
    gloss = en.split(" — ")[0].strip()
    gloss = re.sub(r"\s*\([^()]*[가-힣ㄱ-ㅎㅏ-ㅣ][^()]*\)", "", gloss)
    return re.sub(r"[가-힣ㄱ-ㅎㅏ-ㅣ]+", "____", gloss).strip(" /;")


def items(deck, words, task, count, now=None, *, daily_size=None):
    if daily_size is not None:
        count = min(count, daily_size, 30)
    now = now or srs.utc_now()
    if task in ("review", "due"):
        limit = 0 if task == "due" else srs.NEW_PER_SESSION
        keys = [c["ko"] for c in srs.build_session(deck, words, now, count, limit)]
    elif task == "practice":
        keys = random.sample(list(words), min(count, len(words)))
    elif task == "learn":
        seen = _seen(deck, words)
        limit = count if daily_size is not None else min(count, srs.NEW_PER_SESSION)
        keys = [k for k in words if k not in seen][:limit]
        random.shuffle(keys)
    elif task == "weak":
        keys = _weak(deck, _seen(deck, words))[:count]
    elif task == "test":
        keys = _eligible(deck, _seen(deck, words), now)
        random.shuffle(keys)
        # Rotate through untested words before sampling repeats.
        keys.sort(key=lambda k: deck.get("practice", {}).get(k, {}).get("tested", ""))
        keys = keys[:count]
    else:
        raise ValueError("Unknown vocabulary task")
    run = uuid4().hex
    result = []
    for ko in keys:
        en = words[ko]
        prompt = prompt_gloss(en)
        result.append({"show": f"Type the Korean:  {prompt}", "accept": [ko],
                       "answer": ko, "speech": ko, "meaning": f"{ko} — {en}",
                       "srs_key": ko, "srs_en": en, "task": task,
                       "run": run, "size": len(keys)})
    return result


def preview(batch, library):
    from .lexicon import Lexicon

    lexicon = Lexicon(library)
    return attach_hanja([{"ko": i["answer"], "en": i["srs_en"].split(" — ")[0],
             "meanings": lexicon.get(i["answer"])} for i in sorted(batch, key=lambda i: i["answer"])], library)


def answer(directory, item, correct, task, now=None, typed=""):
    """Reload on every answer so interleaved browser sessions share one deck."""
    now = now or srs.utc_now()
    ko = item["srs_key"]
    if correct and len(item["accept"]) > 1:
        from .typing_drill import normalize_typed

        def key(text):
            return normalize_typed(text).replace(" ", "")

        ko = next((w for w in item["accept"] if key(w) == key(typed)), ko)
    with _lock:
        deck = srs.load_deck(directory, strict=True)
        record_answer(deck, item, ko, correct, task, now)
        srs.save_deck(deck, directory)
        return deck


def goal_dates(now):
    return now.date().isoformat(), (now.date() + timedelta(days=1)).isoformat()


def goal_words(deck, date):
    # Old records implicitly credited the day on which the answer was given.
    return {ko for ko, entry in deck.get("practice", {}).items()
            if any(counts.get("goal_date", day) == date for day, counts in entry.get("days", {}).items())}


def today_count(deck, now, date=None):
    return len(goal_words(deck, date or now.date().isoformat()))


def review_pools(deck, words, now):
    date = now.date().isoformat()
    practiced = {ko for ko, entry in deck.get("practice", {}).items() if date in entry.get("days", {})}
    today = (practiced | goal_words(deck, date)) & words.keys()
    return {"today": today, "past": _seen(deck, words) - today}


def record_answer(deck, item, ko, correct, task, now):
    entry = deck.setdefault("practice", {}).setdefault(ko, {
        "first": now.isoformat(), "hits": 0, "total": 0, "days": {}})
    entry["correct"] = correct
    entry["last"] = now.isoformat()
    date = now.date().isoformat()
    day = entry["days"].setdefault(date, {"hits": 0, "total": 0})
    # Re-reviewing an early word on the same day must not credit two goals.
    if not day["total"] and item.get("goal_date", date) != date:
        day["goal_date"] = item["goal_date"]
    for counter in (entry, day):
        counter["total"] += 1
        counter["hits"] += int(correct)
    card = deck["cards"].get(ko)
    # Recall successes and early retests must not inflate Leitner boxes.
    due = not card or (srs._due_at(card) or now) <= now
    if not correct:
        day["reinforced"] = False
    if not correct or (task in ("review", "due", "learn", "test", "practice") and due):
        srs.record(deck, ko, item.get("srs_en", ""), correct, now)
    if task == "test":
        entry["tested"] = now.isoformat()
        runs = deck.setdefault("checkpoints", {})
        run = runs.setdefault(item["run"], {"hits": 0, "total": 0, "size": item["size"]})
        run["hits"] += int(correct)
        run["total"] += 1
        run["at"] = now.isoformat()
        if not correct:
            run.setdefault("missed", []).append(ko)


def report(deck, words, now=None):
    now = now or srs.utc_now()
    seen = _seen(deck, words)
    cards = deck.get("cards", {})
    practice = deck.get("practice", {})
    tests = sorted((r for r in deck.get("checkpoints", {}).values() if r["total"] == r["size"]),
                   key=lambda r: r["at"], reverse=True)
    daily = {}
    for days_ago in range(6, -1, -1):
        date = (now.date() - timedelta(days=days_ago)).isoformat()
        daily[date] = {"date": date, "hits": 0, "total": 0, "words": 0, "reinforced": 0}
    week = {"hits": 0, "total": 0}
    for k in seen:
        for date, counts in practice.get(k, {}).get("days", {}).items():
            if date in daily:
                daily[date]["words"] += 1
                daily[date]["reinforced"] += int(counts.get("reinforced", False))
                for key in week:
                    daily[date][key] += counts[key]
                    week[key] += counts[key]
    first = min((datetime.fromisoformat(practice[k]["first"]) if k in practice else _last(deck, k) or now
                 for k in seen), default=now)
    anchor = datetime.fromisoformat(tests[0]["at"]) if tests else first
    eligible = len(_eligible(deck, seen, now))
    next_test = anchor + timedelta(days=7) if seen else None
    due = bool(eligible and next_test and next_test <= now)
    return {"total": len(words), "seen": len(seen), "week": week, "daily": list(daily.values()),
            "due": sum(c["ko"] in words for c in srs.due_cards(deck, now)),
            "mastered": sum(cards.get(k, {}).get("box", 0) >= srs.MAX_BOX for k in seen),
            "weak": _weak(deck, seen), "tests": tests, "next_test": next_test.isoformat() if next_test else None, "test_due": due, "eligible": eligible}


def stage(deck, ko):
    card = deck.get("cards", {}).get(ko)
    if card:
        return int(card.get("box", 1))
    return int(ko in deck.get("practice", {}))


def word_rows(deck, words, now=None):
    now = now or srs.utc_now()
    weak = set(_weak(deck, _seen(deck, words)))
    rows = []
    for ko, gloss in words.items():
        card = deck.get("cards", {}).get(ko, {})
        entry = deck.get("practice", {}).get(ko, {})
        due = srs._due_at(card)
        rows.append({"ko": ko, "en": gloss.split(" — ")[0], "stage": stage(deck, ko),
                     "weak": ko in weak, "due": bool(due and due <= now), "next": card.get("due"),
                     "hits": entry.get("hits", 0), "total": entry.get("total", 0),
                     "lapses": card.get("lapses", 0), "groups": [],
                     "today": now.date().isoformat() in entry.get("days", {}),
                     "reinforced": entry.get("days", {}).get(now.date().isoformat(), {}).get("reinforced", False)})
    return rows


def daily_queue(deck, words, groups, now, goal_date=None):
    """Rank distinct headwords across all sources, skipping today's attempts."""
    from itertools import zip_longest

    date = now.date().isoformat()
    practice = deck.get("practice", {})
    done = {ko for ko, entry in practice.items() if date in entry.get("days", {})}
    # Use the real clock for due dates even when planning tomorrow early.
    done |= goal_words(deck, date)
    if goal_date:
        date = goal_date
        done |= goal_words(deck, date)
    available = words.keys() - done
    seen = _seen(deck, words) & available
    due = [c["ko"] for c in srs.due_cards(deck, now) if c["ko"] in available]
    plan = [{"ko": k, "task": "due"} for k in due]
    remaining = seen.difference(due)
    weak = _weak(deck, remaining)
    plan.extend({"ko": k, "task": "weak"} for k in weak)

    # Rotate through topics and use a reproducible order for the whole UTC day.
    rng = random.Random(date)
    pools = []
    unseen = available - seen
    for keys in groups.values():
        pool = sorted(keys & unseen)
        if pool:
            rng.shuffle(pool)
            pools.append((len(keys & done), pool))
            unseen.difference_update(pool)
    rng.shuffle(pools)
    pools.sort(key=lambda pair: pair[0])
    for row in zip_longest(*(pool for _, pool in pools)):
        plan.extend({"ko": k, "task": "learn"} for k in row if k is not None)

    # Only use early reviews when no new or due words remain.
    cards = deck.get("cards", {})
    early = sorted(remaining.difference(weak), key=lambda k: (cards.get(k, {}).get("due", ""), k))
    plan.extend({"ko": k, "task": "practice"} for k in early)
    return plan[:100]  # largest daily goal in the web app


def dashboard(directory, library, *, include_words=False):
    from .flashcards import gloss_map
    from .wordlists import load_wordlists, wordlist_dirs_for, list_word_sets, words_for_set

    deck = srs.load_deck(directory)
    words = gloss_map(library_dir=library)
    now = srs.utc_now()
    result = report(deck, words, now)
    titles = {}
    groups = {}
    dirs = wordlist_dirs_for(library)
    for meta in list_word_sets(dirs):
        titles["set:" + meta["id"]] = meta["title"]
        groups["set:" + meta["id"]] = {w["ko"] for w in words_for_set(meta["id"], dirs)}
    for word in load_wordlists(dirs):
        if word["unit"]:
            groups.setdefault("unit:" + word["unit"], set()).add(word["ko"])
    if include_words:
        from .pos import CLASS_LABELS, word_class

        uncovered = words.keys() - set().union(*groups.values())
        for ko in sorted(uncovered):
            kind = word_class(ko, words[ko].split(" — ")[0])
            name = "auto:" + kind
            titles[name] = CLASS_LABELS.get(kind, "Expressions and other words")
            groups.setdefault(name, set()).add(ko)
        date, tomorrow = goal_dates(now)
        result["goal"] = {"date": date, "words": today_count(deck, now)}
        result["plan"] = daily_queue(deck, words, groups, now)
        result["tomorrow"] = {"date": tomorrow, "words": today_count(deck, now, tomorrow),
                              "plan": daily_queue(deck, words, groups, now, tomorrow)}
        result["review_counts"] = {name: len(pool) for name, pool in review_pools(deck, words, now).items()}
    seen = _seen(deck, words)
    due = {c["ko"] for c in srs.due_cards(deck, now)}
    weak = set(result["weak"])
    mastered = {k for k in seen if deck["cards"].get(k, {}).get("box", 0) >= srs.MAX_BOX}
    result["groups"] = [{"scope": name, "title": titles.get(name, name[5:].replace("-", " ").title()),
                         "seen": len(keys & seen), "total": len(keys),
                         "due": len(keys & due), "weak": len(keys & weak), "mastered": len(keys & mastered)}
                        for name, keys in groups.items()]
    if include_words:
        from .lexicon import Lexicon

        rows = word_rows(deck, words, now)
        from .study_notes import load_notes
        from .vocab_lesson import snapshot

        result["resume"] = snapshot(deck.get("lesson"))
        notes = load_notes(library, words)
        for row in rows:
            if row["ko"] in notes:
                row["support"] = notes[row["ko"]]
        Lexicon(library).attach(rows)
        attach_hanja(rows, library)
        by_key = {row["ko"]: row for row in rows}
        for name, keys in groups.items():
            for ko in keys:
                if ko in by_key:
                    by_key[ko]["groups"].append(name)
        result["words"] = rows
        result["intervals"] = [0, *srs.BOX_INTERVALS_DAYS.values()]
    else:
        result["tests"] = result["tests"][:5]
    return result
