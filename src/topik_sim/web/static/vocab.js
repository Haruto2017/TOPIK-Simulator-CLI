"use strict";

const VOCAB_STAGES = ["Unseen", "Learning", "Familiar", "Building", "Retaining", "Mastered"];
const vocabNumber = n => n.toLocaleString();

function openVocabularySession(view) {
  state.views.set(view.id, view);
  if (!view.meta.preview) return go(`#/drill/${view.id}`);
  state.deck = {
    title: "Preview new words", kind: "vocab", vocabulary: true, guided: view.meta.guided, activityId: view.id,
    cards: view.meta.preview.map(w => ({ front: w.ko, back: w.en, hanja: w.hanja, speech: w.ko, meanings: w.meanings, support: w.support })),
    onDone: () => go(`#/drill/${view.id}`),
  };
  go("#/cards");
}

function vocabChoice(key, values, initial, label, update) {
  const selected = Number(localStorage.getItem(key)) || initial;
  return el("select", { "aria-label": label, onchange: e => {
    localStorage.setItem(key, e.target.value);
    if (update) update(Number(e.target.value));
  } }, ...values.map(n => el("option", { value: n, text: n === 0 ? "Automatic" : String(n), selected: selected === n })));
}

function dailySelection(p, goal, date) {
  const target = date === p.tomorrow.date ? p.tomorrow : p.goal;
  return (target.plan || p.plan).slice(0, Math.max(0, goal - target.words));
}

function dailyBatch(plan, size) {
  if (!plan.length) return [];
  return plan.filter(w => w.task === plan[0].task).slice(0, Math.min(30, size)).map(w => w.ko);
}

async function resumeLesson() {
  const hash = location.hash;
  try {
    const view = await api("POST", "/api/vocab/resume", {});
    if (location.hash === hash) openVocabularySession(view);
  } catch (error) { toast(error.message); }
}

function lessonBanner(saved) {
  const end = el("button", { class: "ghost", text: "End batch", onclick: async () => {
    if (!confirm("End this batch? Your recorded recall scores will be kept.")) return;
    try {
      await api("POST", "/api/vocab/discard", {});
      go("#/vocab");
    } catch (error) { toast(error.message); }
  } });
  return el("section", { class: "card spread vc-resume" },
    el("div", {}, el("strong", { text: "Unfinished batch · " + saved.words + " words" }),
      el("p", { class: "small", text: `Round ${saved.round} · ${GUIDED_PHASES[saved.phase]} · ${saved.done}/${saved.count}` })),
    el("div", { class: "row" }, el("button", { class: "primary", text: "Resume →", onclick: resumeLesson }), end));
}

async function startDaily(goal, size, button, date) {
  if (button.disabled) return;
  button.disabled = true;
  const hash = location.hash;
  try {
    // Rebuild after every batch, including when another session contributed.
    const p = await api("GET", "/api/vocab/progress");
    if (location.hash !== hash) return;
    if (p.resume) return resumeLesson();
    if (date && date !== p.goal.date && date !== p.tomorrow.date) return go("#/vocab");
    const plan = dailySelection(p, goal, date);
    if (!plan.length) return go("#/vocab");
    const task = plan[0].task;
    const words = dailyBatch(plan, size);
    const view = await api("POST", "/api/drill/start", {
      mode: "vocab", guided: true, task, words, count: words.length, daily_goal: goal, daily_size: size, goal_date: date,
    });
    if (location.hash === hash) openVocabularySession(view);
  } catch (error) { toast(error.message); }
  finally { button.disabled = false; }
}

async function vocabularyView(tab = "today", query = "") {
  const hash = location.hash;
  const size = vocabChoice("vocab.size", [1, 5, 8, 10, 15, 20, 30, 50], 15, "Standalone session size");
  const p = await api("GET", "/api/vocab/progress");
  if (location.hash !== hash) return;
  let launching = false;
  async function run(task, scope = "", words, guided = false, reviewPool, count = Number(size.value)) {
    if (launching) return;
    launching = true;
    try {
      const body = { mode: "vocab", guided: guided || task === "learn" || task === "weak" || task === "due", task, words, review_pool: reviewPool, count };
      if (scope.startsWith("auto:")) {
        body.words = p.words.filter(w => w.groups.includes(scope)).map(w => w.ko);
      } else if (scope) {
        const split = scope.indexOf(":");
        body[scope.slice(0, split)] = scope.slice(split + 1);
      }
      const view = await api("POST", "/api/drill/start", body);
      if (location.hash === hash) openVocabularySession(view);
    } catch (error) { toast(error.message); }
    finally { launching = false; }
  }
  const tabs = [["today", "Today"], ["workshop", "Practice lab"], ["collections", "Collections"], ["words", "Word bank"], ["tests", "Tests & history"]];
  const filter = new URLSearchParams(query).get("filter") || "";
  const body = tab === "workshop" ? await vocabularyWorkshop(p, run)
    : tab === "words" ? vocabularyWords(p, run, filter)
    : tab === "collections" ? vocabularyCollections(p, run)
    : tab === "tests" ? vocabularyTests(p, run) : vocabularyToday(p, run, size);
  if (location.hash !== hash) return;
  render(el("div", { class: "spread vc-heading" },
    el("h1", {}, "Vocabulary ", el("span", { class: "ko", lang: "ko", text: "단어" })),
    ["today","workshop"].includes(tab) ? null : el("label", { class: "row small" }, "Session size", size)),
  el("nav", { class: "vc-tabs", "aria-label": "Vocabulary" },
    ...tabs.map(([id, name]) => el("a", { href: "#/vocab" + (id === "today" ? "" : "/" + id),
      "aria-current": id === tab ? "page" : null }, name,
      id === "tests" && p.test_due ? el("span", { class: "vc-dot", title: "Checkpoint due" }) : null))),
  p.resume ? lessonBanner(p.resume) : null, body);
}

function planGuide(p) {
  const details = el("details", { class: "vc-guide small" },
    el("summary", { text: "How guided rounds work" }),
    el("p", { text: "Each batch focuses on one activity. Your next batch picks up the remaining words automatically. Recognize meanings, choose Korean in context, then write from memory. Reviews begin with writing." }),
    el("p", { text: "Aim for two consecutive correct spellings. Only your first typed answer is scored. Each word counts once per day. Unfinished rounds are saved." }),
    el("p", { text: "Example sentences and comparisons are shown where available. For other words, use the translation to choose the matching Korean." }));
  return details;
}

function vocabularyToday(p, run, size) {
  const today = p.daily[p.daily.length - 1];
  const early = localStorage.getItem("vocab.goalDate") === p.tomorrow.date;
  const target = early ? p.tomorrow : p.goal;
  const switchDay = el("button", { class: "ghost", disabled: !!p.resume,
    text: early ? "Back to today’s goal" : "Work on tomorrow’s goal →",
    onclick: () => {
      localStorage.setItem("vocab.goalDate", early ? p.goal.date : p.tomorrow.date);
      go("#/vocab");
    } });
  const ring = el("div", { class: "vc-ring" });
  const goalText = el("strong");
  const title = el("h2");
  const mix = el("p", { class: "small" });
  const batch = vocabChoice("vocab.dailyBatch", [0, 1, 5, 8, 10, 15, 20, 30], 0, "Daily batch size",
    () => refresh(Number(goal.value)));
  const batchSize = n => Math.min(n, Number(batch.value) || 30);
  const start = el("button", { class: "primary", onclick: () => startDaily(Number(goal.value), batchSize(Number(goal.value)), start, target.date) });
  const refresh = n => {
    const plan = dailySelection(p, n, target.date);
    const labels = { due: "due", weak: "weak", learn: "new", practice: "extra review" };
    title.textContent = plan.length ? (early ? "Tomorrow’s plan" : "Today’s plan") : target.words >= n ? "Daily goal complete" : "No more words available";
    mix.textContent = plan.length ? Object.entries(labels).map(([task, label]) => {
      const count = plan.filter(w => w.task === task).length;
      return count ? count + " " + label : "";
    }).filter(Boolean).join(" · ") + " · Selected across collections" : "You can still practice any collection below.";
    const next = dailyBatch(plan, batchSize(n)).length;
    start.textContent = (target.words ? "Continue" : "Start") + " daily plan · " +
      next + (next === 1 ? " word →" : " words →");
    start.hidden = !plan.length || !!p.resume;
    start.style.display = start.hidden ? "none" : "";
    ring.style.setProperty("--fill", Math.min(100, target.words * 100 / n) + "%");
    ring.replaceChildren(el("div", {}, el("b", { text: vocabNumber(target.words) }), el("small", { text: "of " + n })));
    goalText.textContent = target.words >= n ? "Goal reached" : `${n - target.words} words to go`;
  };
  const goal = vocabChoice("vocab.goal", [5, 10, 15, 20, 30, 50, 100], 30, "Daily word goal", refresh);
  refresh(Number(goal.value));
  const queue = (name, count, task, note, action) =>
    el("section", { class: "card vc-queue" },
      el("div", { class: "spread" }, el("h3", { text: name }), el("strong", { text: vocabNumber(count) })),
      el("p", { class: "small muted", text: note }),
      el("button", { class: task === (p.due ? "due" : "learn") ? "primary" : "",
        disabled: !count, onclick: () => run(task), text: action }));
  const stages = VOCAB_STAGES.map(() => 0);
  for (const w of p.words) stages[w.stage]++;
  const unseen = p.total - p.seen;
  const pending = p.words.filter(w => w.today && !w.reinforced)
    .sort((a, b) => Number(b.weak) - Number(a.weak) || b.lapses - a.lapses);
  return el("div", { class: "vc-today" },
    el("section", { class: "card vc-plan" },
      el("div", { class: "row" }, ring, el("div", { class: "vc-goal" },
        el("label", { class: "row small" }, "Daily goal", goal), goalText,
        el("small", { text: (early ? "Tomorrow" : "Today") + " · " + target.date + " UTC" }))),
      el("div", { class: "vc-prompt" },
        title, mix, start, switchDay,
        early ? el("p", { class: "small muted", text: "These words count toward tomorrow’s goal. Review dates and study history use the actual time." }) : null,
        el("details", { class: "vc-guide vc-settings small" },
          el("summary", { text: "Advanced settings" }),
          el("label", { class: "row" }, "Daily batch size", batch),
          el("p", { class: "muted", text: "Automatic follows your remaining goal, up to 30 words per batch. Choose a smaller size for shorter sessions." }),
          el("label", { class: "row" }, "Standalone session size", size),
          el("p", { class: "muted", text: "Applies to separate drills and tests. Standalone new words and reinforcement are limited to 8." })),
        planGuide(p),
        p.test_due ? el("button", { class: "ghost", text: "Weekly checkpoint due →", onclick: () => run("test") }) : null)),
    el("section", { class: "card stack" },
      el("h2", { text: "Choose a review" }),
      el("p", { class: "small muted", text: "Today includes all words practiced today (UTC) and any studied early for today. Past review samples earlier words at random and excludes today’s words." }),
      el("div", { class: "row" },
        el("button", { text: "Review today’s words · " + p.review_counts.today,
          disabled: !!p.resume || !p.review_counts.today, onclick: () => run("practice", "", undefined, true, "today") }),
        el("button", { text: "Review past words · " + p.review_counts.past + " available",
          disabled: !!p.resume || !p.review_counts.past, onclick: () => run("practice", "", undefined, true, "past") }))),
    today.words ? el("section", { class: "card spread" },
      el("div", {}, el("strong", { text: `${today.reinforced} / ${today.words} reinforced today` }),
        el("p", { class: "small muted", text: "Two correct spellings in a row during guided practice." })),
      pending.length && !p.resume ? el("button", { text: "Reinforce today’s words →",
        onclick: () => run("practice", "", pending.slice(0, Math.min(8, Number(size.value))).map(w => w.ko), true) }) : null) : null,
    el("section", { class: "card spread" },
      el("div", {}, el("h3", { text: "Practice lab" }),
        el("p", { class: "small muted", text: "Ride Line 2, order lunch or try a numbers, counters or colors drill." })),
      el("button", { text: "Explore practice →", onclick: () => go("#/vocab/workshop") })),
    el("div", { class: "vc-queues" },
      queue("Due now", p.due, "due", "Scheduled reviews, oldest first.", "Review due"),
      queue("New words", unseen, "learn", "Preview, recognize, choose and write.", "Learn new"),
      queue("Weak words", p.weak.length, "weak", "Retry words missed on the last attempt.", "Retry misses")),
    el("section", { class: "card vc-stages" },
      el("div", { class: "spread" }, el("h2", { text: "Learning stages" }),
        el("span", { class: "small muted", text: `${vocabNumber(p.seen)} of ${vocabNumber(p.total)} words seen` })),
      el("div", { class: "vc-track" }, ...stages.map((n, i) =>
        el("button", { onclick: () => go("#/vocab/words?filter=" + i) },
          el("small", { text: i + " · " + VOCAB_STAGES[i] }), el("b", { text: vocabNumber(n) }),
          el("span", { text: i ? `${p.intervals[i]} day${i > 1 ? "s" : ""}` : "Start" })))),
      el("p", { class: "small muted", text: "Select a stage to see its words. Days show the review interval. A first correct scheduled answer starts at Familiar. Later due successes advance one stage. A miss returns the word to Learning." })),
    vocabularyWeek(p),
    el("div", { class: "row" },
      el("button", { onclick: () => run("review"), text: "Mixed review" }),
      el("button", { onclick: () => go("#/practice/vocab"), text: "Practice by exam or part of speech" }),
      el("button", { onclick: () => go("#/vocab/tests"), text: "Test history →" })));
}
