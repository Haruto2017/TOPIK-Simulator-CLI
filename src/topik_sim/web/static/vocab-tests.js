"use strict";

function vocabScore({ hits, total }) {
  return total ? Math.round(100 * hits / total) + "%" : "–";
}

// Daily practice is bucketed in UTC on the server, even across local midnight.
function vocabularyWeek(p) {
  const days = p.daily.filter(d => d.total).length;
  const maximum = Math.max(1, ...p.daily.map(d => d.total));
  const chart = el("div", { class: "vt-bars", role: "list", "aria-label": "First attempts per day, UTC" });
  for (const d of p.daily) {
    const weekday = new Date(d.date + "T00:00:00Z").toLocaleDateString("en", { weekday: "short", timeZone: "UTC" });
    const detail = d.date + " UTC · " + (d.total ? d.hits + " of " + d.total + " correct (" + vocabScore(d) + ")" : "No attempts");
    chart.append(el("div", { class: "vt-day", role: "listitem", title: detail, "aria-label": detail },
      el("span", { text: d.total ? d.total.toLocaleString() : "–" }),
      el("div", { class: "vt-track" },
        el("div", { class: "vt-volume", style: "height:" + 100 * d.total / maximum + "%" },
          el("div", { style: "height:" + (d.total ? 100 * d.hits / d.total : 0) + "%" }))),
      el("span", { text: weekday })));
  }
  return el("section", { class: "card vt-week" },
    el("div", { class: "spread" }, el("h2", { text: "Last 7 days" }),
      el("span", { class: "small", text: days + " of 7 days active" })),
    el("div", { class: "row" }, el("strong", { class: "vt-number", text: vocabScore(p.week) }),
      el("span", { class: "small", text: days ? p.week.hits + " of " + p.week.total + " correct on first attempts" : "No graded words this week" })),
    chart,
    el("div", { class: "vt-key" }, el("span", { text: "Correct" }), el("span", { text: "Missed" }), "Daily attempts · UTC"));
}

function vocabTestTime(iso) {
  return el("time", { datetime: iso, text: new Date(iso).toLocaleString(undefined, {
    month: "short", day: "numeric", year: "numeric", hour: "numeric", minute: "2-digit",
  }) });
}

function vocabularyTests(p, run) {
  const schedule = el("div", { class: "vt-schedule" });
  if (p.test_due) schedule.append("Weekly checkpoint due");
  else if (p.next_test && Date.parse(p.next_test) > Date.now()) {
    schedule.append("Next checkpoint · ", vocabTestTime(p.next_test));
  } else if (!p.eligible) schedule.append(p.seen ? "Waiting for eligible words" : "Start with a learning session");
  else schedule.append("Checkpoint available");

  const launch = el("section", { class: "card vt-launch" },
    schedule,
    el("h2", {}, el("strong", { class: "vt-number", text: p.eligible.toLocaleString() }),
      p.eligible === 1 ? " eligible word" : " eligible words"),
    el("p", { text: "Type the Korean from memory. The test draws from your whole library, prioritizing untested words. Each word needs 24 hours since its last practice." }),
    el("div", { class: "row" },
      el("button", { class: "primary", disabled: !p.eligible, text: "Start checkpoint", onclick: () => run("test") }),
      !p.eligible && p.seen < p.total ? el("button", { text: "Learn new words", onclick: () => run("learn") }) : null),
    el("p", { class: "small", text: "Only a finished test sets your next checkpoint seven days later. Individual answers always count toward practice." }));

  const history = el("section", { class: "card vt-history" },
    el("div", { class: "spread" }, el("h2", { text: "Checkpoint history" }),
      el("span", { class: "small", text: "Recent completed tests" })));
  if (!p.tests.length) {
    history.append(el("p", { text: "Complete a checkpoint to see your score and review missed words here." }));
  }
  const words = new Map((p.words || []).map(w => [w.ko, w]));
  for (const t of p.tests) {
    const row = el("div", { class: "vt-result" },
      vocabTestTime(t.at),
      el("div", { class: "vt-meter", "aria-hidden": "true" }, el("div", { style: "width:" + vocabScore(t) })),
      el("span", { text: t.hits + " / " + t.total }),
      el("strong", { text: vocabScore(t) }));
    const entry = el("article", {}, row);
    if (t.missed && t.missed.length) {
      const details = el("details", {}, el("summary", { text: "Review missed words (" + t.missed.length + ")" }));
      for (const ko of t.missed) {
        const word = words.get(ko);
        details.append(el("div", { class: "vt-miss" },
          el("strong", { lang: "ko", text: ko }),
          el("div", {}, word ? word.en : "", meaningsLine(word)), speakButton(ko, "Listen")));
      }
      const keys = t.missed.filter(ko => words.has(ko));
      if (keys.length) details.append(el("button", { text: "Practice these misses",
        onclick: () => run("practice", "", keys) }));
      entry.append(details);
    }
    history.append(entry);
  }
  return el("div", { class: "vt-tests" },
    el("div", { class: "vt-top" }, launch, vocabularyWeek(p)), history);
}
