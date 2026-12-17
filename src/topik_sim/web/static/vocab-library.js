"use strict";

// A word can belong to several collections but always has one shared schedule.
function vocabularyCollections(p, run) {
  const search = el("input", { type: "text", placeholder: "Search collections", "aria-label": "Search collections" });
  const category = el("select", { "aria-label": "Collection type" },
    el("option", { value: "", text: "All collections" }),
    el("option", { value: "set:", text: "Word sets" }),
    el("option", { value: "auto:", text: "Automatic groups" }),
    el("option", { value: "unit:", text: "Study units" }));
  const dueOnly = el("input", { type: "checkbox" });
  const results = el("div", { class: "vl-collections" });
  const status = el("div", { class: "small vl-note", role: "status" });

  function collection(g) {
    const unseen = g.total - g.seen;
    const percent = g.total ? (100 * g.seen / g.total) : 0;
    const action = (task, text, count) => el("button", {
      text: text + " · " + count, disabled: !count, onclick: () => run(task, g.scope),
      class: (task === "due" && count) || (task === "learn" && !g.due && count) ? "primary" : "",
    });
    return el("article", { class: "card vl-collection" },
      el("div", { class: "spread" },
        el("span", { class: "vl-caption", text: g.scope.startsWith("set:") ? "Word set" : g.scope.startsWith("auto:") ? "Auto · Part of speech" : "Study unit" }),
        el("a", { href: "#/vocab/words?filter=" + encodeURIComponent(g.scope), text: "Browse " + g.total + " →",
          "aria-label": "Browse " + g.title })),
      el("h3", { text: g.title }),
      el("div", { class: "vl-meter" },
        el("div", { style: "width:" + percent + "%" })),
      el("div", { class: "spread vl-note small" },
        el("span", { text: g.seen + " / " + g.total + " seen" }),
        el("span", { text: g.mastered + " mastered" })),
      el("div", { class: "row vl-actions" }, action("learn", "Learn", unseen),
        action("due", "Due", g.due), action("weak", "Weak", g.weak)));
  }

  function update() {
    const q = search.value.trim().normalize().toLowerCase();
    const groups = p.groups.filter(g => g.scope.startsWith(category.value) && (!dueOnly.checked || g.due)
      && [g.title, g.scope].join(" ").normalize().toLowerCase().includes(q));
    status.textContent = groups.length ? groups.length + " collections · Shared words keep their progress across collections."
      : "No matching collections. Try a different search or filter.";
    results.replaceChildren(...groups.map(collection));
  }
  search.oninput = category.onchange = dueOnly.onchange = update;
  update();
  return el("section", { class: "vl-browser stack" },
    el("div", { class: "row vl-search" }, search, category,
      el("label", { class: "row small" }, dueOnly, "Due now")), status, results);
}

function vocabularyWords(p, run, filter = "") {
  const names = new Map(p.groups.map(g => [g.scope, g.title]));
  const search = el("input", { type: "text", placeholder: "Search 한국어, 漢字, English, 中文 or 日本語",
    "aria-label": "Search words and meanings" });
  const option = (value, text) => el("option", { value, text });
  const group = el("select", { "aria-label": "Collection" }, option("", "All collections"),
    ...p.groups.map(g => option(g.scope, g.title)));
  const stage = el("select", { "aria-label": "Learning stage" }, option("", "All stages"),
    ...VOCAB_STAGES.map((s, i) => option(String(i), s)));
  const queue = el("select", { "aria-label": "Review queue" }, option("", "All queues"),
    option("due", "Due now"), option("weak", "Weak words"));
  const sort = el("select", { "aria-label": "Sort words" }, option("ko", "Korean · 가나다"),
    option("next", "Next review"), option("lapses", "Most lapses"));
  if (names.has(filter)) group.value = filter;
  else if (/^[0-5]$/.test(filter)) stage.value = filter;
  else if (filter === "due" || filter === "weak") queue.value = filter;

  const status = el("div", { class: "small vl-note", role: "status" });
  const action = el("div");
  const list = el("div", { class: "card vl-words" });
  const pages = el("div", { class: "spread small" });
  const index = p.words.map(w => ({ w, text: [w.ko, w.hanja, w.en, w.zh, w.ja].join(" ").normalize().toLowerCase() }));
  const collator = new Intl.Collator("ko");
  const perPage = 25;
  let page = 0, matches = [];

  function row(w) {
    const when = w.next ? new Date(w.next).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "Unscheduled";
    return el("details", { class: "vl-word" },
      el("summary", {},
        el("strong", { lang: "ko" }, w.ko, hanjaLabel(w.hanja)),
        el("span", { class: "vl-gloss", text: w.en }),
        el("span", { class: "vl-tags" },
          w.due && el("span", { class: "vl-due", text: "Due" }),
          w.weak && el("span", { text: "Weak" }),
          el("span", { class: "pill" + (w.stage ? " on" : ""), text: VOCAB_STAGES[w.stage] }))),
      el("div", { class: "vl-detail stack" },
        el("div", { class: "row" }, speakButton(w.ko, "Listen"), meaningsLine(w)),
        el("div", { class: "row small" },
          el("span", { text: w.total ? w.hits + "/" + w.total + " first attempts correct" : "No recorded first attempts" }),
          el("span", { text: w.lapses + " lapses" }),
          el("span", { text: "Next review · " + when })),
        vocabSupport(w.support),
        w.groups.length ? el("div", { class: "row small" }, ...w.groups.map(key =>
          el("a", { href: "#/vocab/words?filter=" + encodeURIComponent(key), text: names.get(key) || key }))) : null));
  }

  function draw() {
    const first = page * perPage;
    const shown = matches.slice(first, first + perPage);
    status.textContent = matches.length ? (first + 1) + "–" + (first + shown.length) + " of " + matches.length + " · Open a word for details"
      : "No words match these filters.";
    list.replaceChildren(...shown.map(row));
    list.hidden = !matches.length;
    pages.replaceChildren();
    if (matches.length <= perPage) return;
    function turn(by) {
      page += by;
      draw();
      list.scrollIntoView({ block: "start" });
      list.querySelector("summary").focus({ preventScroll: true });
    }
    pages.append(el("button", { text: "← Previous", disabled: !page, onclick: () => turn(-1) }),
      el("span", { text: "Page " + (page + 1) + " of " + Math.ceil(matches.length / perPage) }),
      el("button", { text: "Next →", disabled: first + perPage >= matches.length, onclick: () => turn(1) }));
  }

  function update() {
    page = 0;
    const q = search.value.trim().normalize().toLowerCase();
    matches = index.filter(({ w, text }) => text.includes(q) && (!group.value || w.groups.includes(group.value))
      && (!stage.value || String(w.stage) === stage.value) && (!queue.value || w[queue.value])).map(x => x.w);
    matches.sort((a, b) => {
      if (sort.value === "lapses" && a.lapses !== b.lapses) return b.lapses - a.lapses;
      if (sort.value === "next" && a.next !== b.next) return (a.next || "~") < (b.next || "~") ? -1 : 1;
      return collator.compare(a.ko, b.ko);
    });
    // Use the scheduled queues when they match the current selection.
    action.replaceChildren();
    const task = !stage.value ? queue.value : stage.value === "0" && !queue.value ? "learn" : "";
    if (task && !q && matches.length) {
      action.append(el("button", { class: "primary", text: { due: "Review due", weak: "Retry weak words", learn: "Learn new words" }[task],
        onclick: () => run(task, group.value) }));
    } else if (matches.length) {
      action.append(el("button", { class: "primary", text: "Practice matches",
        onclick: () => run("practice", "", matches.map(w => w.ko)) }));
    }
    draw();
  }
  search.oninput = group.onchange = stage.onchange = queue.onchange = sort.onchange = update;
  update();
  return el("section", { class: "vl-browser stack" },
    el("div", { class: "row vl-search" }, search, group),
    el("div", { class: "row" }, stage, queue, sort,
      el("button", { class: "ghost", text: "Reset", onclick: () => {
        search.value = group.value = stage.value = queue.value = "";
        sort.value = "ko";
        update();
      } })),
    el("div", { class: "spread" }, status, action), list, pages);
}
