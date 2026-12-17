from __future__ import annotations

"""JSON API over the simulator core, independent of any HTTP plumbing.

``WebApp.handle(method, path, query, body)`` returns ``(status, payload)``
where the payload is a JSON-safe dict, or ``(bytes, content_type)`` for
audio. ``server.py`` bridges this to a stdlib HTTP server; tests drive
``handle`` directly, offline, with a stubbed synthesizer.

Design rules, mirroring the shell:

- Exams run through the same ``ExamSession`` state machine and attempt
  files, so web attempts resume in the CLI and vice versa.
- Question payloads never include the answer or the explanation; those
  arrive only in the answer response. Listening questions withhold the
  transcript while audio is available (``/transcript`` reveals it on
  request, exactly like the shell command).
- Typed practice grades server-side with the shell's rules: NFC normalize,
  whitespace-insensitive, digits rejected when the item says so, option
  numbers accepted for choice items, dictation by diff accuracy.
"""

import json
import re
import threading
import unicodedata
from pathlib import Path
from typing import Any

from .. import __version__, vocab_lesson
from ..hanja import attach_hanja, load_hanja

from ..activities import missed_question_ids
from ..attempts import save_attempt_to_dir
from ..content import ContentValidationError, ExamPack, load_pack
from ..grading import grade_question  # noqa: F401  (re-exported for tests)
from ..library import DEFAULT_LIBRARY_DIR, latest_packs, load_pack_ref
from ..media import media_mime_type, question_audio_file, question_image_file
from ..session import ExamSession
from ..tts import (
    TTSConfig,
    collect_question_speech_texts,
    DIALOGUE_MODES,
    collect_speech_segments,
    splits_dialogue,
    voice_for_role,
    is_listening_question,
    transcript_text,
)

_SAFE_NAME = re.compile(r"^[\w.@-]+$")


class ApiError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def _normalize(text: str) -> str:
    """Match the shell's typed-drill key: NFC, whitespace-insensitive, and
    trailing sentence punctuation dropped (a sentence answer must not fail on
    a missing period)."""
    collapsed = " ".join(unicodedata.normalize("NFC", text).split())
    return collapsed.strip().rstrip(".?!").strip().replace(" ", "")


def _public_question(question: dict[str, Any], number: int, total: int,
                     audio_parts: int, show_transcript: bool) -> dict[str, Any]:
    listening = is_listening_question(question)
    hide = listening and audio_parts > 0 and not show_transcript
    payload = {
        "question_id": question.get("question_id"),
        "number": number,
        "total": total,
        "skill": question.get("skill"),
        "prompt": question.get("prompt", ""),
        "options": [
            {"id": option.get("id"), "text": option.get("text", "")}
            for option in question.get("options", []) or []
        ],
        "answer_type": (question.get("answer") or {}).get("type", ""),
        "points": question.get("points", 1),
        "listening": listening,
        "transcript_hidden": hide,
        "audio_parts": audio_parts,
        "has_image": question_image_file(question) is not None,
    }
    if not hide:
        passage = transcript_text(question) if listening else str(question.get("passage", "") or "")
        if passage:
            payload["passage"] = passage
    return payload


class WebApp:
    def __init__(
        self,
        library_dir: str | Path = DEFAULT_LIBRARY_DIR,
        attempt_dir: str | Path = "data/attempts",
        tts_config: TTSConfig | None = None,
        audio_enabled: bool = True,
        show_transcript: bool = False,
        seed: int | None = None,
        synthesizer: Any = None,
    ) -> None:
        from ..compose import DEFAULT_COMPOSE_PATH
        from ..courses import DEFAULT_COURSES_PATH
        from ..dialogues import DEFAULT_DIALOGUES_PATH
        from ..facts import DEFAULT_FACTS_PATH

        self.library_dir = Path(library_dir)
        self.attempt_dir = Path(attempt_dir)
        self.tts_config = tts_config or TTSConfig()
        self.audio_enabled = audio_enabled
        self.show_transcript = show_transcript
        self.seed = seed
        self.courses_path = DEFAULT_COURSES_PATH
        self.facts_path = DEFAULT_FACTS_PATH
        self.compose_path = DEFAULT_COMPOSE_PATH
        self.dialogues_path = DEFAULT_DIALOGUES_PATH
        self._synthesizer = synthesizer  # tests inject a fake; None = real TTS
        self._activities: dict[str, dict[str, Any]] = {}
        self._next_id = 0
        self._audio_failed = False
        # ThreadingHTTPServer runs requests concurrently; serialize state
        # mutations so a double-click can never submit an answer twice.
        self._write_lock = threading.Lock()

    # ------------------------------------------------------------ plumbing

    def handle(self, method: str, path: str, query: dict[str, str] | None = None,
               body: dict[str, Any] | None = None) -> tuple[int, Any]:
        query = query or {}
        body = body or {}
        method = method.upper()
        try:
            if method == "POST":
                with self._write_lock:
                    return self._route(method, path.rstrip("/") or "/", query, body)
            return self._route(method, path.rstrip("/") or "/", query, body)
        except ApiError as exc:
            return exc.status, {"error": str(exc)}
        except (ValueError, KeyError, OSError, ContentValidationError) as exc:
            return 400, {"error": str(exc)}

    def _route(self, method: str, path: str, query: dict[str, str],
               body: dict[str, Any]) -> tuple[int, Any]:
        parts = [p for p in path.split("/") if p]
        if not parts or parts[0] != "api":
            raise ApiError(404, f"Unknown path: {path}")
        parts = parts[1:]

        if parts == ["state"] and method == "GET":
            return 200, self.state()
        if parts == ["packs"] and method == "GET":
            return 200, {"packs": self.packs()}
        if len(parts) == 3 and parts[0] == "packs" and parts[2] == "sections" and method == "GET":
            return 200, {"sections": self.pack_sections(parts[1])}
        if parts == ["setup"] and method == "POST":
            from ..workspace import setup_workspace

            return 200, setup_workspace(library_dir=self.library_dir)
        if parts == ["attempts"] and method == "GET":
            return 200, {"attempts": self.attempts()}
        if parts == ["stats"] and method == "GET":
            from ..stats import collect_stats

            return 200, collect_stats(self.attempt_dir, self.library_dir)
        if parts == ["practice", "log"] and method == "GET":
            from ..practice_log import load_practice_log, practice_summary, weak_items

            log = load_practice_log(self.attempt_dir)
            return 200, {
                "runs": list(reversed(log["runs"][-30:])),
                "weak": weak_items(log),
                "summary": practice_summary(log),
            }
        if parts == ["doctor"] and method == "GET":
            from ..doctor import run_checks

            checks = run_checks(library_dir=self.library_dir)
            return 200, {"version": __version__,
                         "checks": [{"status": c[0], "name": c[1], "detail": c[2]} for c in checks]}
        if parts == ["report"] and method == "GET":
            return 200, {"markdown": self.report(query.get("file", ""))}
        if parts == ["tts"]:
            if method == "POST":
                self.update_tts(body)
            return 200, self.tts_state()
        if parts == ["say"] and method == "GET":
            return self._audio_response(query.get("text", ""), slow=query.get("slow") == "1")
        if parts == ["keyboard"] and method == "GET":
            from ..hangul import LAYOUT_ROWS

            rows = [[None if cell is None else {"key": cell[0], "jamo": cell[1], "shift": cell[2]}
                     for cell in row] for row in LAYOUT_ROWS]
            return 200, {"rows": rows}
        if parts == ["hangul"] and method == "GET":
            from ..hangul_guide import guide

            return 200, guide()
        if parts == ["sounds"] and method == "GET":
            from ..pronunciation import guide

            return 200, guide()
        if parts == ["colors", "guide"] and method == "GET":
            from ..colors import cheat_sheet as colors_cheat_sheet

            return 200, colors_cheat_sheet()
        if parts == ["numbers", "guide"] and method == "GET":
            from ..numbers import cheat_sheet

            return 200, cheat_sheet()
        if parts == ["conjugation", "forms"] and method == "GET":
            from ..conjugation import DRILL_FORMS

            forms = [{"key": "mix", "display": "Mixed — random endings"}]
            forms += [{"key": s["key"], "display": s["display"]} for s in DRILL_FORMS]
            return 200, {"forms": forms}
        if parts == ["lookup"] and method == "GET":
            from ..lookup import search_library

            return 200, search_library(query.get("q", ""), self.library_dir)

        if parts == ["exam", "start"] and method == "POST":
            return 200, self.start_exam(body)
        if parts == ["exam", "resume"] and method == "POST":
            return 200, self.resume_exam(str(body.get("file", "")))
        if parts == ["exam", "drill"] and method == "POST":
            return 200, self.start_drill_from_attempt(str(body.get("file", "")))
        if parts == ["exam", "review"] and method == "POST":
            return 200, self.start_review(str(body.get("pack", "")))
        if parts == ["exam", "course"] and method == "POST":
            return 200, self.start_course_exam(str(body.get("pack", "")), str(body.get("course_id", "")))
        if parts == ["review", "due"] and method == "GET":
            return 200, {"due": self.review_due()}

        if parts == ["drill", "start"] and method == "POST":
            return 200, self.start_practice(body)

        if parts[:2] == ["vocab", "workshop"]:
            from .. import vocab_workshop

            if len(parts) == 2 and method == "GET":
                return 200, vocab_workshop.handle(self.attempt_dir, self.library_dir, "", {})
            if len(parts) == 3 and method == "POST":
                result = vocab_workshop.handle(self.attempt_dir, self.library_dir, parts[2], body)
                if "feedback" in result:
                    attach_hanja([result["feedback"]], self.library_dir)
                return 200, result

        if parts == ["vocab", "resume"] and method == "POST":
            from .. import vocab_srs

            lesson = vocab_srs.load_deck(self.attempt_dir, strict=True).get("lesson")
            if not lesson:
                raise ApiError(400, "No unfinished vocabulary lesson.")
            return 200, self._open_lesson(lesson, lesson.get("preview"))

        if parts == ["vocab", "discard"] and method == "POST":
            vocab_lesson.discard(self.attempt_dir)
            self._close_lessons()
            return 200, {"discarded": True}

        if parts == ["vocab", "progress"] and method == "GET":
            from ..vocab_progress import dashboard

            return 200, dashboard(self.attempt_dir, self.library_dir, include_words=True)

        if parts == ["vocab", "classes"] and method == "GET":
            return 200, {"classes": self.vocab_classes()}

        if parts == ["vocab", "list"] and method == "GET":
            listing = self.vocab_list(query)
            attach_hanja(listing["words"], self.library_dir)
            return 200, listing

        if parts == ["vocab", "sets"] and method == "GET":
            return 200, {"sets": [{k: v for k, v in s.items() if k != "file"} for s in self._word_sets()]}

        if parts == ["deck", "flashcards"] and method == "GET":
            status, payload = self._flashcard_deck(query)
            from ..lexicon import Lexicon

            attach_hanja(payload["cards"], self.library_dir)
            Lexicon(self.library_dir).attach(payload["cards"])  # adds zh / ja per card
            return status, payload

        if parts == ["deck", "grammar"] and method == "GET":
            from ..grammar import build_grammar_cards

            pack = self._resolve_pack(query["pack"]) if query.get("pack") else None
            limit = int(query.get("count", 20))
            cards = build_grammar_cards(pack=pack, library_dir=None if pack else self.library_dir,
                                        seed=self.seed, limit=limit)
            return 200, {"cards": cards, "title": pack.title if pack else "every imported pack"}
        if parts == ["compose", "lessons"] and method == "GET":
            from ..compose import filter_lessons, lesson_sentences, load_lessons

            lessons = load_lessons(self.compose_path)
            if query.get("query"):
                lessons = filter_lessons(lessons, query["query"])
            return 200, {"lessons": [
                {"id": lesson.get("id"), "pattern": lesson.get("pattern"),
                 "meaning": lesson.get("meaning"), "example": lesson.get("example"),
                 "example_en": lesson.get("example_en", ""), "note": lesson.get("note", ""),
                 "level": lesson.get("level"), "sentences": lesson_sentences(lesson)}
                for lesson in lessons
            ]}
        if parts == ["dialogues"] and method == "GET":
            from ..dialogues import load_dialogues

            return 200, {"dialogues": load_dialogues(self.dialogues_path)}
        if parts == ["facts"] and method == "GET":
            from ..facts import filter_facts, load_facts

            facts = load_facts(self.facts_path)
            if query.get("query"):
                facts = filter_facts(facts, query["query"])
            return 200, {"facts": facts}

        if parts == ["path"] and method == "GET":
            from ..curriculum import (
                DEFAULT_CURRICULUM_PATH, load_curriculum, resolve_units, unit_status,
            )

            units = resolve_units(load_curriculum(DEFAULT_CURRICULUM_PATH), self.library_dir,
                                  self.courses_path, self.compose_path, self.dialogues_path)
            return 200, {"units": [
                {**unit, "status": unit_status(unit, self.attempt_dir)} for unit in units
            ]}
        if parts == ["courses"] and method == "GET":
            return 200, {"packs": self.courses()}
        if len(parts) == 3 and parts[:2] == ["courses", "lesson"] and method == "GET":
            return 200, self.course_lesson(query.get("pack", ""), parts[2])

        if len(parts) >= 2 and parts[0] == "activity":
            return self._route_activity(method, parts[1], parts[2:], query, body)

        raise ApiError(404, f"Unknown API path: {path}")

    def _route_activity(self, method: str, activity_id: str, rest: list[str],
                        query: dict[str, str], body: dict[str, Any]) -> tuple[int, Any]:
        activity = self._activities.get(activity_id)
        if activity is None:
            raise ApiError(404, f"No active session {activity_id}. It may have been paused.")
        if not rest and method == "GET":
            return 200, self.activity_view(activity_id)
        if rest == ["answer"] and method == "POST":
            return 200, self.answer(activity_id, str(body.get("value", "")))
        if rest == ["pause"] and method == "POST":
            return 200, self.pause(activity_id)
        if rest == ["transcript"] and method == "POST":
            return 200, self.reveal_transcript(activity_id)
        if rest == ["hint"] and method == "POST":
            return 200, self.exam_hint(activity_id)
        if rest == ["audio"] and method == "GET":
            return self.activity_audio(activity_id, int(query.get("part", 0)),
                                       slow=query.get("slow") == "1")
        if rest == ["image"] and method == "GET":
            return self.activity_image(activity_id)
        if rest == ["say"] and method == "GET":
            return self.activity_say(activity_id)
        raise ApiError(404, f"Unknown activity action: {'/'.join(rest)}")

    # ------------------------------------------------------------- lookups

    def _resolve_pack(self, ref: str) -> ExamPack:
        if not ref:
            raise ApiError(400, "A pack reference is required.")
        path = Path(ref)
        if path.exists():
            return load_pack(path)
        return load_pack_ref(ref, self.library_dir)

    def _attempt_path(self, name: str) -> Path:
        if not name or not _SAFE_NAME.match(name):
            raise ApiError(400, f"Bad attempt file name: {name!r}")
        path = self.attempt_dir / name
        if not path.exists():
            raise ApiError(404, f"Attempt file not found: {name}")
        return path

    def _register(self, activity: dict[str, Any]) -> str:
        self._next_id += 1
        activity_id = f"a{self._next_id}"
        self._activities[activity_id] = activity
        activity["id"] = activity_id
        return activity_id

    # ------------------------------------------------------------ overview

    def state(self) -> dict[str, Any]:
        from .. import srs, vocab_srs
        from ..practice_log import load_practice_log, practice_summary, weak_items

        queue = srs.load_queue(srs.queue_path_for(self.attempt_dir))
        log = load_practice_log(self.attempt_dir)
        return {
            "version": __version__,
            "packs": self.packs(),
            "attempts": self.attempts()[:10],
            "courses": self.courses(),
            "review_due": srs.due_counts_by_pack(queue),
            "vocab_due": vocab_srs.due_count(vocab_srs.load_deck(self.attempt_dir)),
            "practice": {"summary": practice_summary(log), "weak": weak_items(log, limit=10)},
            "tts": self.tts_state(),
        }

    def packs(self) -> list[dict[str, Any]]:
        from ..stats import pack_progress

        try:
            entries = latest_packs(self.library_dir)
        except (OSError, ValueError, KeyError):
            entries = []
        progress = pack_progress(self.attempt_dir)
        for entry in entries:
            note = progress.get(entry.get("pack_id"), {})
            entry["progress"] = note
        return entries

    def pack_sections(self, pack_id: str) -> list[dict[str, Any]]:
        """A pack's sections, so the exam screen can offer them as choices
        instead of asking the learner to know the section ids by heart."""
        pack = self._resolve_pack(pack_id)
        sections = []
        for section in pack.sections:
            sections.append({
                "section_id": section.get("section_id", ""),
                "title": section.get("title", "") or section.get("section_id", ""),
                "count": len(section.get("questions", []) or []),
                "time_limit_minutes": section.get("time_limit_minutes"),
            })
        return sections

    def attempts(self) -> list[dict[str, Any]]:
        results = []
        if not self.attempt_dir.exists():
            return results
        for path in sorted(self.attempt_dir.glob("*.json"),
                           key=lambda p: p.stat().st_mtime, reverse=True):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if not isinstance(data, dict) or "attempt_id" not in data:
                continue  # queue/progress files share the directory
            answered = len(data.get("answers", []))
            total = len(data.get("question_ids", []))
            results.append({
                "file": path.name,
                "attempt_id": data.get("attempt_id"),
                "pack_id": data.get("pack_id"),
                "pack_version": data.get("pack_version"),
                "activity": data.get("activity", "exam"),
                "status": data.get("status"),
                "progress": [answered, total],
                "updated_at": data.get("updated_at"),
            })
        return results

    def _flashcard_deck(self, query: dict[str, str]) -> tuple[int, dict[str, Any]]:
        """Vocabulary cards for one part of speech, study-path unit, or pack."""
        from ..flashcards import build_deck, wordlist_deck

        word_set = self._word_set_param(query.get("set"))
        if word_set:  # one named word set, whole
            return 200, {"cards": wordlist_deck(self.library_dir, word_set=word_set["id"]),
                         "title": word_set["title"]}
        word_class = self._word_class_param(query.get("pos"))
        if word_class:  # one part of speech across every list
            from ..pos import CLASS_LABELS

            cards = wordlist_deck(self.library_dir, word_class=word_class)
            if not cards:
                raise ApiError(400, f"No {CLASS_LABELS[word_class]} in the word lists.")
            return 200, {"cards": cards, "title": CLASS_LABELS[word_class]}
        unit = str(query.get("unit", "") or "").strip()
        if unit:  # a study-path stage's own vocabulary
            cards = wordlist_deck(self.library_dir, unit=unit)
            if not cards:
                raise ApiError(400, f"No vocabulary for unit {unit!r}.")
            return 200, {"cards": cards, "title": unit}
        pack = self._resolve_pack(query.get("pack", ""))
        cards = build_deck(pack, seed=self.seed)
        if not cards:  # a pack with no taught notes still has mined words
            cards = wordlist_deck(self.library_dir, pack.pack_id)
        return 200, {"cards": cards, "title": pack.title}

    @staticmethod
    def _word_class_param(value: Any) -> str | None:
        """Canonical part-of-speech id from a ``pos`` parameter (400 if unknown)."""
        from ..pos import normalize_class

        raw = str(value or "").strip()
        if not raw:
            return None
        word_class = normalize_class(raw)
        if word_class is None:
            raise ApiError(400, "pos must be one of noun, verb, adjective, adverb")
        return word_class

    def _word_sets(self) -> list[dict[str, Any]]:
        from ..wordlists import list_word_sets, wordlist_dirs_for

        return list_word_sets(wordlist_dirs_for(self.library_dir))

    def _word_set_param(self, value: Any) -> dict[str, Any] | None:
        """The named word set from a ``set`` parameter (400 if unknown)."""
        wanted = str(value or "").strip().lower()
        if not wanted:
            return None
        for word_set in self._word_sets():
            if word_set["id"].lower() == wanted:
                return word_set
        raise ApiError(400, f"No word set {value!r}.")

    def vocab_list(self, query: dict[str, str]) -> dict[str, Any]:
        """A printable word list for one scope (set, unit, pos, or pack)."""
        from ..vocab_list import vocab_listing

        word_set = self._word_set_param(query.get("set"))
        word_class = self._word_class_param(query.get("pos"))
        unit = str(query.get("unit", "") or "").strip()
        pack = self._resolve_pack(query["pack"]) if query.get("pack") else None
        if not (word_set or word_class or unit or pack):
            raise ApiError(400, "Choose a word set, study-path stage, part of speech, or pack.")
        listing = vocab_listing(self.library_dir, pack=pack, unit=unit or None,
                                word_class=word_class, word_set=word_set)
        if not listing["words"]:
            raise ApiError(400, f"No vocabulary for {listing['scope']}.")
        return listing

    def vocab_classes(self) -> list[dict[str, Any]]:
        """The four part-of-speech sets with how many words each holds."""
        from ..flashcards import wordlist_deck
        from ..pos import CLASS_LABELS, WORD_CLASSES, class_counts

        counts = class_counts(wordlist_deck(self.library_dir))
        return [{"id": name, "label": CLASS_LABELS[name], "count": counts[name]} for name in WORD_CLASSES]

    def tts_state(self) -> dict[str, Any]:
        return {
            "enabled": self.audio_enabled,
            "provider": self.tts_config.provider,
            "volume": self.tts_config.volume,
            "speed": self.tts_config.speed,
            "voice": self.tts_config.speaker_id,
            "style": self.tts_config.style,
            "voice_male": self.tts_config.male_speaker_id,
            "voice_female": self.tts_config.female_speaker_id,
            "dialogue": self.tts_config.dialogue_voices,
            "temperature": self.tts_config.temperature,
            "failed": self._audio_failed,
        }

    def update_tts(self, body: dict[str, Any]) -> None:
        from dataclasses import replace

        if "enabled" in body:
            self.audio_enabled = bool(body["enabled"])
        changes: dict[str, Any] = {}
        if body.get("volume") is not None:
            volume = float(body["volume"])
            if volume <= 0:
                raise ApiError(400, "volume must be greater than 0")
            changes["volume"] = volume
        if body.get("speed") is not None:
            speed = float(body["speed"])
            if speed <= 0:
                raise ApiError(400, "speed must be greater than 0")
            changes["speed"] = speed
        if body.get("voice"):
            changes["speaker_id"] = str(body["voice"])
        if "voice_male" in body:
            changes["male_speaker_id"] = str(body.get("voice_male") or "").strip() or None
        if "voice_female" in body:
            changes["female_speaker_id"] = str(body.get("voice_female") or "").strip() or None
        if body.get("dialogue") is not None:
            mode = str(body["dialogue"]).strip().lower()
            if mode not in DIALOGUE_MODES:
                raise ApiError(400, "dialogue must be 'split' or 'single'")
            changes["dialogue_voices"] = mode
        if "style" in body:  # empty string = back to the engine default
            changes["style"] = str(body.get("style") or "").strip()
        if "temperature" in body:
            if body["temperature"] in (None, ""):
                changes["temperature"] = None
            else:
                temperature = float(body["temperature"])
                if not 0.0 < temperature <= 2.0:
                    raise ApiError(400, "temperature must be between 0 and 2")
                changes["temperature"] = temperature
        if changes:
            self.tts_config = replace(self.tts_config, **changes)
        self._audio_failed = False  # settings changed; try again

    def report(self, name: str) -> str:
        from ..attempts import load_attempt
        from ..report import build_report

        attempt = load_attempt(self._attempt_path(name))
        pack = self._resolve_pack(f"{attempt['pack_id']}@{attempt['pack_version']}")
        return build_report(attempt, pack)

    # ---------------------------------------------------------------- exams

    def start_exam(self, body: dict[str, Any]) -> dict[str, Any]:
        pack = self._resolve_pack(str(body.get("pack", "")))
        limit = int(body["limit"]) if body.get("limit") else None
        session = ExamSession.start(
            pack, self.attempt_dir,
            section_id=str(body["section"]) if body.get("section") else None,
            limit=limit,
        )
        return self._exam_view(self._register({"kind": "exam", "session": session}))

    def resume_exam(self, name: str) -> dict[str, Any]:
        from ..attempts import load_attempt

        path = self._attempt_path(name)
        attempt = load_attempt(path)
        if attempt.get("status") == "completed":
            raise ApiError(400, "That attempt is already completed — drill it instead.")
        pack = self._resolve_pack(f"{attempt['pack_id']}@{attempt['pack_version']}")
        session = ExamSession.resume(path, pack)
        return self._exam_view(self._register({"kind": "exam", "session": session}))

    def start_drill_from_attempt(self, name: str) -> dict[str, Any]:
        from ..activities import create_drill_attempt
        from ..attempts import load_attempt

        source = load_attempt(self._attempt_path(name))
        pack = self._resolve_pack(f"{source['pack_id']}@{source['pack_version']}")
        attempt = create_drill_attempt(pack, source)
        attempt_path = save_attempt_to_dir(attempt, self.attempt_dir)
        session = ExamSession(pack, attempt, attempt_path)
        return self._exam_view(self._register({"kind": "exam", "session": session}))

    def start_review(self, pack_ref: str) -> dict[str, Any]:
        from .. import srs

        pack = self._resolve_pack(pack_ref)
        queue = srs.load_queue(srs.queue_path_for(self.attempt_dir))
        attempt = srs.create_review_attempt(pack, queue)
        attempt_path = save_attempt_to_dir(attempt, self.attempt_dir)
        session = ExamSession(pack, attempt, attempt_path)
        return self._exam_view(self._register({"kind": "exam", "session": session}))

    def start_course_exam(self, pack_ref: str, course_id: str) -> dict[str, Any]:
        from ..courses import courses_for

        pack = self._resolve_pack(pack_ref)
        course = next((c for c in courses_for(pack.pack_id, self.courses_path)
                       if str(c.get("id")) == course_id), None)
        if course is None:
            raise ApiError(404, f"No course {course_id!r} for {pack.pack_id}.")
        session = ExamSession.start(pack, self.attempt_dir,
                                    question_ids=course["question_ids"], activity="course")
        return self._exam_view(self._register({
            "kind": "exam", "session": session,
            "course": {"pack_id": pack.pack_id, "course_id": course_id},
        }))

    def review_due(self) -> dict[str, int]:
        from .. import srs

        queue = srs.load_queue(srs.queue_path_for(self.attempt_dir))
        return srs.due_counts_by_pack(queue)

    def _exam_view(self, activity_id: str) -> dict[str, Any]:
        activity = self._activities[activity_id]
        session: ExamSession = activity["session"]
        question = session.current_question()
        answered, total = session.progress()
        earned, available = session.running_score()
        view: dict[str, Any] = {
            "id": activity_id,
            "kind": "exam",
            "activity": session.activity,
            "pack_id": session.pack.pack_id,
            "pack_title": session.pack.title,
            "progress": [answered, total],
            "score": [earned, available],
            "remaining_seconds": session.remaining_seconds(),
            "done": question is None,
        }
        if question is not None:
            if question_audio_file(question) is not None:
                audio_parts = 1  # official recording; playable even with TTS off
            else:
                texts = self._question_speech_texts(question)
                audio_parts = len(texts) if self._audio_on() and is_listening_question(question) else 0
            view["question"] = _public_question(
                question, session.question_number(), total, audio_parts, self.show_transcript
            )
            if activity.get("presented_qid") != question.get("question_id"):
                session.mark_presented()
                activity["presented_qid"] = question.get("question_id")
                activity["hint_index"] = 0  # hints restart with each question
        return view

    def activity_view(self, activity_id: str) -> dict[str, Any]:
        activity = self._activities[activity_id]
        if activity["kind"] == "exam":
            return self._exam_view(activity_id)
        return self._drill_view(activity_id)

    def answer(self, activity_id: str, value: str) -> dict[str, Any]:
        activity = self._activities[activity_id]
        if activity["kind"] == "exam":
            return self._answer_exam(activity, value)
        return self._answer_drill(activity, value)

    def _answer_exam(self, activity: dict[str, Any], value: str) -> dict[str, Any]:
        session: ExamSession = activity["session"]
        question = session.current_question()
        if question is None:
            raise ApiError(400, "No question is awaiting an answer.")
        from ..report import describe_correct_answer

        result = session.submit(value)
        response: dict[str, Any] = {
            "correct": bool(result.get("correct")),
            "needs_review": bool(result.get("needs_review")),
            "points": [result.get("points_awarded", 0), result.get("max_points", 0)],
            "correct_answer": describe_correct_answer(question),
            "explanation": question.get("explanation", {}) or {},
            "finished": not session.has_remaining(),
        }
        correct_option = (question.get("answer") or {}).get("correct_option_id")
        if correct_option is not None:  # lets the client mark the option rows
            response["correct_option_id"] = str(correct_option)
        if is_listening_question(question):
            response["transcript"] = transcript_text(question)
        if response["finished"]:
            response["summary"] = self._finalize_exam(activity)
        return response

    def _finalize_exam(self, activity: dict[str, Any]) -> dict[str, Any]:
        from .. import srs

        session: ExamSession = activity["session"]
        attempt = session.finalize()
        queue_path = srs.queue_path_for(self.attempt_dir)
        queue = srs.load_queue(queue_path)
        if srs.record_attempt(queue, attempt):
            srs.save_queue(queue, queue_path)
        course = activity.get("course")
        if course:
            from ..courses import mark_done

            mark_done(self.attempt_dir, course["pack_id"], course["course_id"])
        earned, available = session.running_score()
        missed = missed_question_ids(attempt)
        self._activities.pop(activity["id"], None)
        result = attempt.get("result", {}) or {}
        return {
            "score": [earned, available],
            "total_points": result.get("total_points", available),
            "missed": len(missed),
            "attempt_file": session.attempt_path.name,
            "activity": session.activity,
            "course_completed": bool(course),
            "review_due": len(srs.due_items(queue)),
        }

    def exam_hint(self, activity_id: str) -> dict[str, Any]:
        """One vocabulary hint per call, like the shell's /hint."""
        activity = self._activities[activity_id]
        if activity["kind"] != "exam":
            raise ApiError(400, "Hints only apply to exam questions.")
        question = self._displayed_question(activity)
        if question is None:
            raise ApiError(400, "No question is awaiting an answer.")
        vocabulary = (question.get("explanation") or {}).get("vocabulary", [])
        index = int(activity.get("hint_index", 0))
        if not vocabulary:
            return {"hint": None, "message": "No hints are available for this question."}
        if index >= len(vocabulary):
            return {"hint": None, "message": "No more hints — you have seen them all."}
        item = vocabulary[index]
        activity["hint_index"] = index + 1
        note = f" ({item['note']})" if item.get("note") else ""
        return {
            "hint": f"{item.get('ko', '?')} — {item.get('en', '?')}{note}",
            "shown": index + 1,
            "total": len(vocabulary),
        }

    def reveal_transcript(self, activity_id: str) -> dict[str, Any]:
        activity = self._activities[activity_id]
        if activity["kind"] == "exam":
            question = self._displayed_question(activity)
            if question is None:
                raise ApiError(400, "No open question.")
            return {"transcript": transcript_text(question) or str(question.get("passage", ""))}
        item = self._current_item(activity)
        return {"transcript": str(item.get("answer", ""))}

    def pause(self, activity_id: str) -> dict[str, Any]:
        activity = self._activities.pop(activity_id, None) or {}
        if activity.get("kind") == "exam":
            # Attempt files save after every answer; nothing else to do.
            session: ExamSession = activity["session"]
            return {"paused": True, "attempt_file": session.attempt_path.name}
        if activity.get("lesson"):
            return {"paused": True, "saved": True}
        done = activity.get("index", 0)
        if done:  # stopped-early runs still count as practice done today
            self._record_drill(activity, done=done)
        return {"paused": True, "completed_items": done,
                "hits": activity.get("hits", 0), "recorded": bool(done)}

    # ------------------------------------------------------------- practice

    def start_practice(self, body: dict[str, Any]) -> dict[str, Any]:
        mode = str(body.get("mode", ""))
        pack = self._resolve_pack(str(body["pack"])) if body.get("pack") else None
        count = int(body.get("count") or 0)
        meta: dict[str, Any] = {}

        if mode == "typing" and body.get("advanced"):
            from ..typing_drill import build_advanced_typing_items

            items = build_advanced_typing_items(
                pack=pack, library_dir=None if pack else self.library_dir,
                compose_path=self.compose_path, count=count or 12, seed=self.seed,
            )
            if not items:
                raise ApiError(400, "No words or sentences available for advanced typing yet.")
            label = "Advanced typing"
        elif mode == "typing":
            from ..flashcards import gloss_map
            from ..typing_drill import build_typing_items

            targets = build_typing_items(
                seed=self.seed, pack=pack, count=count or 12,
                library_dir=None if pack else self.library_dir,
            )
            meanings = gloss_map(pack=pack, library_dir=None if pack else self.library_dir)
            items = []
            for target in targets:
                item = {"show": target, "accept": [target], "answer": target, "speech": target}
                if target in meanings:
                    item["meaning"] = meanings[target]
                items.append(item)
            label = "Typing practice"
        elif mode == "numbers":
            from ..numbers import build_number_items

            items = build_number_items(seed=self.seed, count=count or 10,
                                       category=body.get("category") or None)
            label = "Number practice"
        elif mode == "colors":
            from ..colors import build_color_items

            items = build_color_items(seed=self.seed, count=count or 10,
                                      category=body.get("category") or None)
            label = "Color practice"
        elif mode == "sounds":
            from ..pronunciation import build_pronunciation_items

            items = build_pronunciation_items(seed=self.seed, count=count or 10,
                                              rule_id=body.get("rule") or None)
            label = "Pronunciation"
        elif mode == "conjugate":
            from ..conjugation import build_conjugation_items

            items = build_conjugation_items(
                pack=pack, library_dir=None if pack else self.library_dir,
                seed=self.seed, count=count or 12, form_key=body.get("form") or "mix",
            )
            if not items:
                raise ApiError(400, "No conjugatable verbs found. Import a pack first.")
            label = "Conjugation"
        elif mode == "recall":
            from ..flashcards import build_recall_items

            unit = str(body.get("unit", "") or "").strip()
            word_class = self._word_class_param(body.get("pos"))
            word_set = self._word_set_param(body.get("set"))
            if unit or word_class or word_set:
                from ..flashcards import recall_items_from_cards, wordlist_deck
                from ..pos import CLASS_LABELS

                cards = wordlist_deck(self.library_dir, unit=unit or None, word_class=word_class,
                                      word_set=word_set["id"] if word_set else None)
                if not cards:
                    raise ApiError(400, f"No vocabulary for unit {unit!r}." if unit
                                   else f"No {CLASS_LABELS[word_class]} in the word lists." if word_class
                                   else f"Word set {word_set['id']!r} is empty.")
                items = recall_items_from_cards(cards, seed=self.seed, count=count or 10)
            else:
                items = build_recall_items(pack=pack, library_dir=self.library_dir,
                                           seed=self.seed, count=count or 10)
            label = "Vocab recall"
        elif mode == "vocab":
            from .. import vocab_srs
            from ..flashcards import gloss_map

            unit = str(body.get("unit", "") or "").strip()
            word_class = self._word_class_param(body.get("pos"))
            word_set = self._word_set_param(body.get("set"))
            if unit or word_class or word_set:  # scope the review to a stage, part of speech, or set
                from ..flashcards import wordlist_deck
                from ..pos import CLASS_LABELS

                glosses = {c["ko"]: c["en"] for c in
                           wordlist_deck(self.library_dir, unit=unit or None, word_class=word_class,
                                         word_set=word_set["id"] if word_set else None)}
                if not glosses:
                    raise ApiError(400, f"No vocabulary for unit {unit!r}." if unit
                                   else f"No {CLASS_LABELS[word_class]} in the word lists." if word_class
                                   else f"Word set {word_set['id']!r} is empty.")
            elif pack is not None:  # scope the review to one exam's vocabulary
                from ..flashcards import wordlist_deck

                glosses = dict(gloss_map(pack=pack))
                for card in wordlist_deck(self.library_dir, pack.pack_id):
                    glosses.setdefault(card["ko"], card["en"])
            else:
                glosses = gloss_map(library_dir=self.library_dir)
            if not glosses:
                raise ApiError(400, "No vocabulary found. Import a pack first.")
            deck = vocab_srs.load_deck(self.attempt_dir)
            from .. import vocab_progress as vp

            task = str(body.get("task") or "review")
            if task not in vp.LABELS or (task == "test" and (unit or word_class or word_set or pack)):
                raise ApiError(400, "Choose learn, due, review, weak, or a library-wide test.")
            now = vocab_srs.utc_now()
            if "review_pool" in body:
                pool = body["review_pool"]
                if task != "practice" or pool not in ("today", "past") or "daily_goal" in body or "words" in body:
                    raise ApiError(400, "Choose today's words or past words for a separate review.")
                keys = vp.review_pools(deck, glosses, now)[pool]
                if not keys:
                    raise ApiError(400, "No words available in this review group yet.")
                glosses = {k: glosses[k] for k in sorted(keys)}
                if pool == "today":
                    count = len(keys)
            elif task == "practice" or "words" in body:
                if task == "test":
                    raise ApiError(400, "Checkpoints draw from the entire library.")
                selected = body.get("words")
                if not isinstance(selected, list) or not selected or any(
                        not isinstance(k, str) or k not in glosses for k in selected):
                    raise ApiError(400, "Choose words from the current library.")
                glosses = {k: glosses[k] for k in selected}
            meta = {"srs": True, "task": task}
            if "daily_goal" in body:
                goal = body["daily_goal"]
                size = body.get("daily_size", 30)
                if (type(goal) is not int or not 1 <= goal <= 100 or type(size) is not int
                        or not 1 <= size <= 50 or task not in ("due", "weak", "learn", "practice")):
                    raise ApiError(400, "Invalid daily plan settings.")
                size = min(goal, size, 30)
                count = count or size
                date = body.get("goal_date", now.date().isoformat())
                if date not in vp.goal_dates(now):
                    raise ApiError(400, "Choose today or tomorrow. Refresh your plan.")
                meta.update(daily_goal=goal, daily_size=size, goal_date=date)
            items = vp.items(deck, glosses, task, max(1, count or 15),
                             daily_size=meta.get("daily_size"))
            if not items:
                raise ApiError(400, {"learn": "All words in this selection have been seen.",
                                     "test": "Study first, then wait 24 hours for a checkpoint.",
                                     "weak": "No weak words in this selection.",
                                     "due": "No words due in this selection.",
                                     "review": "Nothing due for review right now — come back later."}[task])
            if "goal_date" in meta:
                for item in items:
                    item["goal_date"] = meta["goal_date"]
            label = {"today": "Today’s words", "past": "Past words"}.get(body.get("review_pool"), vp.LABELS[task])
            if task == "learn":
                meta["preview"] = vp.preview(items, self.library_dir)
        elif mode == "dictation":
            from ..dictation import collect_dictation_turns

            if pack is None:
                raise ApiError(400, "Dictation needs a pack.")
            turns = collect_dictation_turns(pack, limit=count or None)
            texts = [turn["text"] for turn in turns]
            roles = {turn["text"]: turn["role"] for turn in turns}
            if not texts:
                raise ApiError(400, f"{pack.pack_id} has no listening transcripts.")
            items = [{
                "show": "Listen and type what you hear.",
                "accept": [text], "answer": text, "speech": text, "dictation": True,
                "speech_role": roles.get(text),
            } for text in texts]
            label = "Dictation"
        elif mode == "misses":
            from ..practice_log import build_misses_items

            items = build_misses_items(self.attempt_dir, self.library_dir, limit=count or 10)
            if not items:
                raise ApiError(400, "No missed items recorded yet — practice first, then drill your misses.")
            label = "Weak items"
        elif mode == "homework":
            from ..courses import courses_for
            from ..homework import build_homework

            if pack is None:
                raise ApiError(400, "Homework needs a pack.")
            course_id = str(body.get("course_id", ""))
            course = next((c for c in courses_for(pack.pack_id, self.courses_path)
                           if str(c.get("id")) == course_id), None)
            if course is None:
                raise ApiError(404, f"No course {course_id!r} for {pack.pack_id}.")
            items = build_homework(course, pack=pack, seed=self.seed,
                                   compose_path=self.compose_path)
            if not items:
                raise ApiError(400, "This lesson has no vocabulary or grammar to practice yet.")
            label = "Homework"
            meta = {"pack_id": pack.pack_id, "course_id": course_id,
                    "lesson_title": course.get("title", ""), "objectives": course.get("objectives", [])}
        else:
            raise ApiError(400, f"Unknown practice mode: {mode!r}")

        if not items:
            raise ApiError(400, "No practice items found. Import a pack first.")
        from ..lexicon import Lexicon

        Lexicon(self.library_dir).decorate_items(items)  # 中文 / 日本語 under every recall prompt
        activity: dict[str, Any] = {
            "kind": "drill", "mode": mode, "label": label, "items": items,
            "index": 0, "hits": 0, "missed": [], "meta": meta,
            # Round loop: missed items come straight back until every one is cleared.
            "loop": bool(body.get("until_correct")) and mode != "vocab",
            "round": 1, "missed_items": [], "first": None,
            "srs_recorded": set(),
        }
        if mode == "vocab" and body.get("guided") is True and task != "test":
            lesson, preview = vocab_lesson.create(items, self.library_dir,
                                                 gloss_map(library_dir=self.library_dir), meta, self.seed)
            vocab_lesson.save_start(self.attempt_dir, lesson)
            return self._open_lesson(lesson, preview)
        if mode == "vocab":
            activity["deck"] = deck  # the SRS deck to reschedule as answers land
        elif mode == "recall":
            from .. import vocab_srs

            # Recall misses come back in tomorrow's review; first pass only.
            activity["deck"] = vocab_srs.load_deck(self.attempt_dir)
        return self._drill_view(self._register(activity))

    def _close_lessons(self):
        for key, activity in list(self._activities.items()):
            if activity.get("lesson"):
                self._activities.pop(key, None)

    @staticmethod
    def _sync_lesson(activity, lesson):
        activity.update(lesson=lesson, items=lesson["items"], index=lesson["index"],
                        hits=lesson["hits"], meta=lesson["meta"], round=lesson["round"])

    def _open_lesson(self, lesson, preview=None):
        self._close_lessons()
        activity = {"kind": "drill", "mode": "vocab", "label": "Guided vocabulary"}
        self._sync_lesson(activity, lesson)
        view = self._drill_view(self._register(activity))
        if preview:
            view["meta"] = dict(view["meta"], preview=preview)
        return view

    def _displayed_question(self, activity: dict[str, Any]) -> dict[str, Any] | None:
        """The question the client is looking at — not the session cursor.

        After an answer the session already points at the next question, but
        the answered card (with its transcript, replay, and hint controls) is
        still on screen until the client fetches the next view. Those controls
        must keep referring to the card they sit on.
        """
        session: ExamSession = activity["session"]
        presented = activity.get("presented_qid")
        if presented:
            try:
                return session.pack.question(presented)
            except (KeyError, ValueError):
                pass
        return session.current_question()

    def _current_item(self, activity: dict[str, Any]) -> dict[str, Any]:
        items = activity["items"]
        index = activity["index"]
        if index >= len(items):
            raise ApiError(400, "This practice session is finished.")
        return items[index]

    def _drill_view(self, activity_id: str) -> dict[str, Any]:
        activity = self._activities[activity_id]
        items = activity["items"]
        index = activity["index"]
        view: dict[str, Any] = {
            "id": activity_id,
            "kind": "drill",
            "mode": activity["mode"],
            "label": activity["label"],
            "progress": [index, len(items)],
            "hits": activity["hits"],
            "meta": activity["meta"],
            "done": index >= len(items),
            "round": activity.get("round", 1),
            "loop": bool(activity.get("loop")),
        }
        if index < len(items):
            item = items[index]
            audio_ok = self._audio_on() and bool(item.get("speech"))
            # Speaking an item whose speech IS the expected answer would give
            # it away — unless that answer is already visible in the prompt
            # (copy-typing modes), or hearing it is the task (dictation).
            accepted = {_normalize(str(answer)) for answer in item["accept"]}
            speech_key = _normalize(str(item.get("speech", "")))
            spoils = (not item.get("dictation") and speech_key in accepted
                      and speech_key not in _normalize(item["show"]))
            show = item["show"]
            if item.get("dictation") and not audio_ok:
                show = f"Type this sentence:  {item['answer']}"  # no TTS: stay usable
            view["item"] = {
                "show": show,
                "index": index + 1,
                "total": len(items),
                "kind": item.get("kind", activity["mode"]),
                "options": item.get("options"),
                "dictation": bool(item.get("dictation")),
                "no_digits": bool(item.get("no_digits")),
                "no_latin": bool(item.get("no_latin")),
                "audio": audio_ok and not spoils,
                "meanings": item.get("meanings"),
            }
            if item.get("swatch"):  # color drills: the browser paints the swatch
                view["item"]["swatch"] = item["swatch"]
                view["item"]["swatch_dark"] = bool(item.get("swatch_dark"))
        return view

    def _answer_drill(self, activity: dict[str, Any], value: str) -> dict[str, Any]:
        from ..dictation import accuracy, feedback_lines
        from ..hangul import keystroke_hint

        item = self._current_item(activity)
        if item.get("no_digits") and any(ch.isdigit() for ch in value):
            return {"retry": True,
                    "message": "Write the number in Korean letters (한글), not digits. Try again."}
        if item.get("no_latin") and any("a" <= ch.lower() <= "z" for ch in value):
            return {"retry": True,
                    "message": "Write the answer in Korean letters (한글), not English. Try again."}
        response: dict[str, Any] = {"retry": False}
        if item.get("dictation"):
            score = accuracy(item["answer"], value)
            correct = score >= 0.999
            response["accuracy"] = round(score, 3)
            response["feedback"] = feedback_lines(item["answer"], value)
        else:
            accepted = {_normalize(answer) for answer in item["accept"]}
            correct = _normalize(value) in accepted
        response["correct"] = correct
        response["expected"] = item.get("reveal") or " / ".join(item["accept"])
        if self._audio_on() and item.get("speech"):
            response["speech"] = item["speech"]  # hear the answer after grading
        if activity.get("mode") in ("vocab", "recall"):
            form = load_hanja(self.library_dir).get(item["answer"])
            if form:
                response["hanja"] = form
        if item.get("meaning"):
            response["meaning"] = item["meaning"]
        if not correct and not item.get("options"):
            response["keys"] = keystroke_hint(item["answer"])
        if activity.get("lesson"):
            lesson = vocab_lesson.grade(self.attempt_dir, activity["lesson"], correct, response)
            self._sync_lesson(activity, lesson)
            if response["finished"]:
                summary = response["summary"]
                activity.update(hits=summary["hits"], missed=summary["missed"])
                self._record_drill(activity, summary["total"])
                self._activities.pop(activity["id"], None)
            return response
        if correct:
            activity["hits"] += 1
        else:
            activity["missed"].append(item.get("miss_key") or item["answer"])
            activity.setdefault("missed_items", []).append(item)
        if activity.get("deck") is not None and item.get("srs_key"):
            from .. import vocab_progress as vp

            key = item["srs_key"]
            recorded = activity["srs_recorded"]
            if key not in recorded:
                previous = vp.stage(activity["deck"], key)
                activity["deck"] = vp.answer(self.attempt_dir, item, correct, item.get("task", "recall"), typed=value)
                recorded.add(key)
                if activity["mode"] == "vocab":
                    card = activity["deck"]["cards"].get(key, {})
                    response.update(previous_stage=previous, stage=vp.stage(activity["deck"], key),
                                    next_due=card.get("due"))
        activity["index"] += 1
        response["finished"] = activity["index"] >= len(activity["items"])
        if response["finished"] and activity.get("loop"):
            next_round = self._next_round(activity)
            if next_round is not None:
                response["finished"] = False
                response["next_round"] = next_round
                return response
        if response["finished"]:
            response["summary"] = self._finish_drill(activity)
        return response

    MAX_DRILL_ROUNDS = 8

    def _next_round(self, activity: dict[str, Any]) -> dict[str, Any] | None:
        """Queue a round of only what was missed; None when everything is clear."""
        import random

        if activity.get("first") is None:  # keep the first pass — what you actually knew
            activity["first"] = {
                "hits": activity["hits"], "total": len(activity["items"]),
                "missed": list(activity["missed"]),
            }
        missed_items = activity.get("missed_items") or []
        if not missed_items or activity.get("round", 1) >= self.MAX_DRILL_ROUNDS:
            return None
        items = list(missed_items)
        random.Random(self.seed).shuffle(items)
        activity["round"] = activity.get("round", 1) + 1
        activity["items"] = items
        activity["index"] = 0
        activity["hits"] = 0
        activity["missed"] = []
        activity["missed_items"] = []
        return {"round": activity["round"], "count": len(items)}

    def _finish_drill(self, activity: dict[str, Any]) -> dict[str, Any]:
        first = activity.get("first")
        if first is not None:  # a looped drill reports and logs its first pass
            activity["hits"] = first["hits"]
            activity["missed"] = list(first["missed"])
            total = first["total"]
        else:
            total = len(activity["items"])
        summary: dict[str, Any] = {
            "hits": activity["hits"],
            "total": total,
            "missed": list(dict.fromkeys(activity["missed"])),
            "rounds": activity.get("round", 1),
            "cleared": bool(first is not None and not activity.get("missed_items")),
        }
        meta = activity["meta"]
        if meta.get("daily_goal"):
            from ..vocab_srs import utc_now

            from ..vocab_progress import today_count

            summary["answered_today"] = today_count(activity["deck"], utc_now(), meta.get("goal_date"))
        if activity["mode"] == "homework" and meta.get("pack_id"):
            from ..homework import record_homework

            entry = record_homework(self.attempt_dir, meta["pack_id"], meta["course_id"],
                                    activity["hits"], total)
            summary["homework"] = entry
        self._record_drill(activity, done=total)
        self._activities.pop(activity["id"], None)
        return summary

    def _record_drill(self, activity: dict[str, Any], done: int) -> None:
        if done <= 0:
            return
        from ..practice_log import record_practice

        record_practice(
            self.attempt_dir,
            mode=activity["mode"],
            label=activity["label"],
            hits=activity["hits"],
            total=done,
            missed=list(activity["missed"]),
            pack_id=activity["meta"].get("pack_id"),
        )

    # -------------------------------------------------------------- courses

    def courses(self) -> list[dict[str, Any]]:
        from ..courses import courses_for, load_progress
        from ..homework import homework_entry, load_homework_progress

        try:
            entries = latest_packs(self.library_dir)
        except (OSError, ValueError, KeyError):
            entries = []
        done_by_pack = load_progress(self.attempt_dir)
        hw_progress = load_homework_progress(self.attempt_dir)
        result = []
        for entry in entries:
            pack_id = str(entry.get("pack_id"))
            lessons = courses_for(pack_id, self.courses_path)
            if not lessons:
                continue
            done = set((done_by_pack.get(pack_id) or {}).keys())
            result.append({
                "pack_id": pack_id,
                "title": entry.get("title", pack_id),
                "lessons": [{
                    "id": lesson.get("id"),
                    "order": lesson.get("order"),
                    "title": lesson.get("title"),
                    "title_ko": lesson.get("title_ko", ""),
                    "objectives": lesson.get("objectives", []),
                    "counts": {
                        "vocabulary": len(lesson.get("new_vocabulary", [])),
                        "grammar": len(lesson.get("new_grammar", [])),
                        "questions": len(lesson.get("question_ids", [])),
                    },
                    "done": str(lesson.get("id")) in done,
                    "homework": homework_entry(hw_progress, pack_id, str(lesson.get("id"))),
                } for lesson in lessons],
            })
        return result

    def course_lesson(self, pack_ref: str, course_id: str) -> dict[str, Any]:
        from ..courses import courses_for

        pack = self._resolve_pack(pack_ref)
        course = next((c for c in courses_for(pack.pack_id, self.courses_path)
                       if str(c.get("id")) == course_id), None)
        if course is None:
            raise ApiError(404, f"No course {course_id!r} for {pack.pack_id}.")
        return {"pack_id": pack.pack_id, "lesson": course}

    # ---------------------------------------------------------------- audio

    def _audio_on(self) -> bool:
        return self.audio_enabled and not self._audio_failed

    def _question_speech_texts(self, question: dict[str, Any]) -> list[dict[str, Any]]:
        """Speaker turns (text + role); one audio part per turn."""
        if not is_listening_question(question):
            return []
        return collect_speech_segments(question, include_prompt=False,
                                       split_speakers=splits_dialogue(self.tts_config))

    def _synthesize(self, text: str, slow: bool = False, voice: str | None = None) -> Path:
        if not text.strip():
            raise ApiError(400, "Nothing to speak.")
        if not self._audio_on():
            raise ApiError(503, "TTS is disabled or unavailable.")
        from dataclasses import replace

        config = self.tts_config
        if voice:  # a speaker turn: the voice that role uses
            config = replace(config, speaker_id=voice)
        if slow:  # 'say that again, slowly' — 3/4 speed, cached separately
            config = replace(config, speed=max(0.4, config.speed * 0.75))
        try:
            if self._synthesizer is not None:
                return Path(self._synthesizer(text, config))
            from ..tts import synthesize_many

            return synthesize_many([text], config)[0]
        except ApiError:
            raise
        except Exception as exc:  # engine/model/subprocess failures
            self._audio_failed = True
            raise ApiError(503, f"TTS failed: {exc}") from exc

    def _audio_response(self, text: str, slow: bool = False, voice: str | None = None) -> tuple[int, Any]:
        path = self._synthesize(text, slow=slow, voice=voice)
        return 200, (path.read_bytes(), "audio/wav")

    def activity_audio(self, activity_id: str, part: int, slow: bool = False) -> tuple[int, Any]:
        activity = self._activities[activity_id]
        if activity["kind"] == "exam":
            question = self._displayed_question(activity)
            if question is None:
                raise ApiError(400, "No open question.")
            media = question_audio_file(question)
            if media is not None:  # official recording beats TTS; no slow variant
                return 200, (media.read_bytes(), media_mime_type(media))
            segments = self._question_speech_texts(question)
            if not segments or part >= len(segments):
                raise ApiError(404, "No audio for this question.")
            segment = segments[part]
            return self._audio_response(segment["text"], slow=slow,
                                        voice=voice_for_role(segment.get("role"), self.tts_config))
        item = self._current_item(activity)
        role = item.get("speech_role")
        return self._audio_response(str(item.get("speech", "")), slow=slow,
                                    voice=voice_for_role(role, self.tts_config) if role else None)

    def activity_image(self, activity_id: str) -> tuple[int, Any]:
        activity = self._activities[activity_id]
        if activity["kind"] != "exam":
            raise ApiError(404, "No image for this activity.")
        question = self._displayed_question(activity)
        if question is None:
            raise ApiError(400, "No open question.")
        media = question_image_file(question)
        if media is None:
            raise ApiError(404, "No image for this question.")
        return 200, (media.read_bytes(), media_mime_type(media))

    def activity_say(self, activity_id: str) -> tuple[int, Any]:
        return self.activity_audio(activity_id, 0)
