# Content Contract

Content packs are JSON files. The current schema version is:

```json
"topik-sim.content.v1"
```

> This file covers exam packs. Three overlay data sets are documented at the end: **Korea Facts** (`content/facts/`, backs `/facts`), **Compose Lessons** (`content/compose/`, backs `/compose`), and **Guided Courses** (`content/courses/`, backs `/course`).

## Pack Shape

```json
{
  "schema_version": "topik-sim.content.v1",
  "pack_id": "topik-i-reading-set-001",
  "pack_version": "0.1.0",
  "title": "TOPIK I Reading Set 001",
  "topik_level": "TOPIK_I",
  "language_pair": "ko-en",
  "source_type": "original",
  "sections": []
}
```

Required pack fields:

- `schema_version`
- `pack_id`: a slug of lowercase letters, digits, hyphens, or underscores (it becomes a directory name in the library)
- `pack_version`: semantic content version for import and reproducibility; letters, digits, dots, and hyphens only
- `title`
- `topik_level`: `TOPIK_I` or `TOPIK_II`
- `language_pair`
- `source_type`: `original`, `licensed`, `public_domain`, or `user_provided`
- `sections`

Optional pack fields:

- `difficulty`: a free-text label shown wherever packs are listed or picked, e.g. `"authentic"`, `"starter (English options)"`, `"level 3-4"`. Use it so learners can tell exam tiers apart at a glance; it is recorded in the library manifest at import.

## Section Shape

```json
{
  "section_id": "reading",
  "title": "Reading",
  "time_limit_minutes": 70,
  "questions": []
}
```

Required section fields:

- `section_id`
- `title`
- `questions`

Optional section fields:

- `time_limit_minutes`
- `instructions`

## Question Shape

```json
{
  "question_id": "r-001",
  "order": 1,
  "skill": "reading",
  "prompt": "Choose the best answer.",
  "passage": "오늘은 날씨가 좋습니다.",
  "options": [
    { "id": "A", "text": "It is raining today." },
    { "id": "B", "text": "The weather is good today." }
  ],
  "answer": {
    "type": "single_choice",
    "correct_option_id": "B"
  },
  "points": 1,
  "explanation": {
    "summary": "The sentence says the weather is good today.",
    "teaching_points": [
      "좋다 means to be good."
    ],
    "vocabulary": [
      { "ko": "날씨", "en": "weather" }
    ],
    "grammar": [
      {
        "pattern": "-습니다",
        "explanation": "Formal polite declarative ending.",
        "example": "날씨가 좋습니다."
      }
    ],
    "common_mistakes": [
      "Do not confuse 좋다 with 춥다."
    ]
  }
}
```

Required question fields:

- `question_id`
- `order`
- `skill`
- `prompt`
- `answer`
- `explanation`

Optional question fields:

- `passage`
- `audio_ref`
- `image_ref`
- `options`
- `points`
- `tags`
- `difficulty`

### Local media references (`file:`)

`audio_ref` and `image_ref` may point at a real recording or picture with a
`file:` prefix, e.g. `"audio_ref": "file:past-papers/topik1-102/audio/1-05.mp3"`
or `"image_ref": "file:past-papers/topik1-102/crops/q05.png"`. Relative paths
resolve against `content/private/` first, then the working directory; absolute
paths are used as given. When the file exists, every surface prefers it over
TTS: the shell and CLI play it directly, the web exam room streams it (and
renders the image above the prompt), and it stays available even with TTS
disabled. When the file is missing the question falls back to the normal
transcript/TTS behavior, so packs with `file:` refs remain usable on machines
without the media. Keep such media out of git — `file:` refs are designed for
personal, never-committed materials (e.g. officially released past papers),
which is why `content/private/` is gitignored.

There is no slow-replay variant for real recordings; `/replay slow` falls back
to TTS from the transcript.

## Supported Answer Types

### Single Choice

```json
{
  "type": "single_choice",
  "correct_option_id": "B"
}
```

Requirements:

- `options` must be present.
- `correct_option_id` must match one option `id`.

### Short Answer

```json
{
  "type": "short_answer",
  "accepted_answers": ["학생", "student"]
}
```

The current grader accepts exact normalized matches. Later versions can add rubric-based grading.

### Multiple Select

```json
{
  "type": "multiple_select",
  "correct_option_ids": ["A", "C"]
}
```

Requirements:

- `options` must be present.
- Every entry in `correct_option_ids` must match an option `id`.
- Learners answer with all correct ids in any order, e.g. `A,C` or `c a`.

### Ordering

```json
{
  "type": "ordering",
  "correct_order": ["B", "C", "A"]
}
```

Requirements:

- At least two `options`.
- `correct_order` lists option ids in the right sequence without repeats.
- Learners answer with the sequence, e.g. `B,C,A`.

### Cloze

```json
{
  "type": "cloze",
  "blanks": [
    { "accepted_answers": ["에"] },
    { "accepted_answers": ["에서"] }
  ]
}
```

Requirements:

- One entry per blank, in passage order; each blank needs at least one accepted answer.
- Learners separate multiple blanks with `/` (also `;` or `|`), e.g. `에 / 에서`.
- Grading is all-or-nothing per question; use one blank per question for partial-credit granularity.

### Withheld material in released papers

Officially released past papers sometimes print a copyright notice instead of a passage or listening
script ("저작권 관련 법령에 따라 … 공개하지 않습니다"). Conventions for packs built from them:

- A listening item whose script is withheld keeps its official `audio_ref`, uses the printed notice as its
  transcript, and carries the tag `transcript-withheld`. It stays fully answerable from the audio.
- A reading item whose passage is withheld cannot be answered, so it is left out of the pack. The optional
  top-level string `source_notes` records which items were omitted and the resulting point total.

### Underlined spans (밑줄 친 부분)

Questions that ask about "the underlined part" mark it inline with `<u>…</u>` in the `prompt`,
`passage`, or an option's `text`:

```json
{ "passage": "시험이 시작되자 교실은 <u>숨소리가 들릴 만큼</u> 조용해졌다." }
```

- `<u>` is the only markup; everything else is plain text. Tags must be balanced and not nested
  (`validate-content` reports the field otherwise).
- The web UI draws a real underline, colour terminals use an ANSI underline, plain output shows `_x_`.
- Speech (TTS) and vocabulary mining strip the tags, so they never read or tokenize them.

### Essay (manual review)

```json
{
  "type": "essay",
  "rubric": {
    "criteria": [
      { "name": "content", "max_points": 2 },
      { "name": "grammar", "max_points": 2 }
    ]
  }
}
```

Requirements:

- `rubric.criteria` is non-empty; each criterion has a `name` and a positive integer `max_points`.
- When the question sets `points`, it must equal the rubric total.
- Essays cannot be auto-graded: the attempt records the response with `needs_review`, awards 0 points, and `python -m topik_sim review-writing <attempt.json>` records per-criterion scores afterwards. An essay counts as correct at half marks or better.
- Essays are excluded from drills and the spaced-repetition queue.

`examples/content/topik_i_formats_pack.json` demonstrates every answer type.

## Authoring Rules

- Every `question_id` must be unique within a pack.
- Every question must include an explanation summary.
- Teaching notes should be useful even when the learner answered correctly.
- Use stable IDs because answer files and learner history depend on them.

## Practice lab scenes

Each original UTF-8 file in `content/vocab_scenes/<id>.json` defines one scenario independent of the exam library. The string `id` matches the filename stem. Reserve `numbers`, `counters`, `colors` and `corrections` for generated activities. Provide `title` and `intro` in English, `ko` as the Korean title, `board` as short Korean reference lines, and `steps` in narrative order. See `metro.json` for a full example.

Each step has one exact public headword in `ko`, a Korean `prompt` with one `____` blank, and four distinct strings in `options`. Put the correct surface form first. Fill the blank literally, including particles and conjugation as needed. Provide `zh` for the completed sentence and `tip` for a short Chinese usage note. Check that the route, prices and dialogue agree across steps. The server shuffles choices and hides feedback until submission. Rebuild uses the completed Korean line as its reference order. No pack import or progress migration is required.

## Vocabulary study notes

Place original teaching examples in `content/study_notes/*.json` or in the local-only `content/private/study_notes/*.json`. Each file maps exact Korean headwords to notes. Private entries load last. Keep each bundled headword in one public file. Existing packs and word lists require no migration.

```json
{
  "우산": {
    "example": "비가 오니까 [우산]을 챙기세요.",
    "zh": "下雨了，请带上雨伞。",
    "related": "양산",
    "contrast": "우산 用来挡雨，양산 用来遮阳。"
  }
}
```

All four strings are required. Mark exactly one Korean surface form in square brackets, including inflection when appropriate. The sentence question hides that span and shows only the Korean sentence and choices. Feedback reveals the completed example and its Chinese translation after submission. The learner selects the dictionary form. Use a different related expression and explain the distinction in Chinese. Match the meaning being tested and keep the answer out of the rest of the sentence. A word without a usable example falls back to choosing Korean from an English prompt.

## Vocabulary Meanings (`topik-sim.lexicon.v1`)

English glosses alone are often too loose to pin a Korean word down, so every vocabulary card and recall
prompt also shows the word's Mandarin (Simplified) and Japanese equivalents. They come from lexicon files
beside the library — `content/lexicon/*.json` (tracked) and `content/private/lexicon/*.json` (personal,
for words that only come from private material):

```json
{
  "schema_version": "topik-sim.lexicon.v1",
  "entries": {
    "학교": { "zh": "学校", "ja": "学校" },
    "쓰다": { "zh": "写 / 用 / 戴", "ja": "書く / 使う / かぶる" }
  }
}
```

- Keys are the Korean headword exactly as it appears in the wordlist or the explanation's `vocabulary`.
- `zh` and `ja` hold dictionary equivalents, not explanations: 1–3 equivalents (`；` in zh, `、` in ja),
  distinct senses separated by ` / `, matching the senses of the English gloss. Verbs and adjectives in
  dictionary form; honorific Korean gets the matching register; set phrases get the phrase used in the
  same situation. Never Hangul, romanization, or pinyin.
- A wordlist entry or an explanation `vocabulary` item may carry `zh`/`ja` inline; inline values win.
- **Required for new vocabulary.** Every word in `content/vocabulary/` and every explanation vocabulary
  word in `content/source/` packs must have both (`tests/test_lexicon.py` fails otherwise). When adding
  words, add their lexicon entries in the same change.
- Shown on: flashcards (card back), recall, spaced vocabulary review, homework recall, and the misses
  drill — shell and web alike.

## Korea Facts (`topik-sim.facts.v1`)

The `/facts` command is backed by the `content/facts/` directory — **one file per genre**, named `<category>.json` (e.g. `music.json`, `film.json`, `history.json`). The loader reads every `*.json` in the directory (sorted) and concatenates them, so adding a genre is just dropping in a new file. It is plain reference content: add or edit freely, no import step (files are read directly). A single `.json` file is also accepted (handy for `--facts-path` and tests).

Each genre file:

```json
{
  "schema_version": "topik-sim.facts.v1",
  "category": "geography",
  "facts": [
    {
      "id": "geo-jeju",
      "category": "geography",
      "title": "Jeju, the volcanic island",
      "fact": "English explanation, one or two sentences. May use **bold** markdown.",
      "korean": "제주도는 아름다운 섬입니다.",
      "korean_en": "Jeju Island is a beautiful island.",
      "vocabulary": [ { "ko": "섬", "en": "island" } ],
      "note": "A short language or culture note. **Bold** renders in the terminal.",
      "tags": ["jeju", "island"]
    }
  ]
}
```

- `id` (unique across the whole directory) and `category` are required in practice; `fact` carries the English text. By convention a file holds only its own category and `id`s are prefixed by genre (`geo-`, `music-`, `film-`, …) to keep them unique.
- `korean` / `korean_en`, `vocabulary` (`ko`/`en` pairs), `note`, and `tags` are optional and shown when present.
- Categories are free-text; current genres include history, geography, politics, literature, food, shopping, sightseeing, language, holidays, science, etiquette, music, film, and pop_culture.
- **One file per genre** means a genre can be expanded in isolation — well-suited to a focused authoring agent owning a single file with no merge conflicts.
- A malformed or missing file is skipped; `/facts` degrades gracefully rather than breaking the app.

## Compose Lessons (`topik-sim.compose.v1`)

The `/compose` command is backed by the `content/compose/` directory — files of **grammar-structure lessons**. Each lesson teaches one structure (a grammar pattern), then drills several English→Korean sentences that all use it. The loader reads every `*.json` in the directory (a single file also works), so a lesson set can be authored in isolation by one author or agent.

```json
{
  "schema_version": "topik-sim.compose.v1",
  "lessons": [
    {
      "id": "want-to",
      "pattern": "-고 싶다",
      "meaning": "to want to (do something)",
      "example": "부산에 가고 싶어요.",
      "example_en": "I want to go to Busan.",
      "note": "Attach **-고 싶어요** to a verb stem. **Bold** renders in the terminal.",
      "match": ["고 싶"],
      "level": 1,
      "sentences": [
        {
          "english": "I want to eat kimchi.",
          "korean": "김치를 먹고 싶어요.",
          "accepted": ["김치를 먹고 싶어요.", "김치를 먹고 싶습니다."]
        }
      ]
    }
  ]
}
```

- `id` (unique across the directory), `pattern` (the structure shown up front), and a non-empty `sentences` list are required; lessons missing these are dropped. Each sentence needs `english` (the prompt) and `korean` (the model).
- `meaning`, `example` / `example_en`, and `note` form the up-front teaching card.
- `accepted` (per sentence) is an optional list of Korean answers that count as correct (defaults to `[korean]`). Grading is whitespace- and trailing-punctuation-tolerant and NFC-normalized — include natural variants (formal `-습니다`, polite `-어요`) rather than relying on exact spelling.
- `match` is an optional list of Korean substrings used to ground the lesson in the learner's imported packs: at runtime `/compose` scans the packs' grammar notes (pattern + example) for these substrings and, if found, shows how often the structure appears and an authentic example sentence from the packs. Choose patterns the packs actually teach so this grounding fires.
- A malformed or missing file is skipped; `/compose` degrades gracefully.

## Guided Courses (`topik-sim.course.v1`)

The `/course` command turns an exam pack into a curriculum. Each pack may have a course file at `content/courses/<pack_id>.json` — an overlay that never modifies the exam pack. A course is a textbook-style lesson: a theme, objectives, a bounded set of new vocabulary and grammar, and the exam questions it covers.

```json
{
  "schema_version": "topik-sim.course.v1",
  "pack_id": "topik-i-authentic-mock-01",
  "title": "...",
  "limits": { "max_new_vocab": 12, "max_new_grammar": 3 },
  "courses": [
    {
      "id": "c01", "order": 1,
      "title": "Greetings", "title_ko": "인사",
      "objectives": ["Greet and introduce yourself"],
      "new_vocabulary": [ { "ko": "이름", "en": "name" } ],
      "new_grammar": [ { "pattern": "-습니다", "explanation": "...", "example": "..." } ],
      "question_ids": ["l-001", "r-001"],
      "review": "one-line wrap-up"
    }
  ]
}
```

Contract (checked by `courses.validate_course_doc`):

- The `question_ids` across all courses **partition the pack**: every question id is covered by exactly one course; none is unknown or duplicated.
- Each course introduces at most `limits.max_new_vocab` new vocabulary and `limits.max_new_grammar` new grammar points. "New" means first appearance: a `ko` headword or grammar `pattern` may not reappear as new in a later course.
- `order` is contiguous `1..K`.
- Vocabulary and grammar are drawn from the covered questions' `explanation` blocks (grounded in the pack, not invented).
- A missing course file simply means the pack has no guided course; `/course` degrades gracefully.
