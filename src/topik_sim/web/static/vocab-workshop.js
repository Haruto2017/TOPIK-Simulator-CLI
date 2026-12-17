"use strict";

const focusTopics = [
  ["numbers", "Numbers", "숫자", "Read prices, dates and train times. Switch between both number systems."],
  ["counters", "Count things", "수량과 단위", "Count objects, choose their units and form quantities."],
  ["colors", "Colors", "색깔", "Name a swatch, describe an object and match formal color names."],
];

async function vocabularyWorkshop(p, run) {
  const endpoint = "/api/vocab/workshop";
  const hash = location.hash;
  const hub = await api("GET", endpoint);
  if (location.hash !== hash) return null;
  const root = el("div", { class: "vw" });
  const titles = { corrections: "Written corrections" };
  for (const scene of hub.scenes) titles[scene.id] = scene.title;
  for (const [id, name] of focusTopics) titles[id] = name;
  const btn = (text, onclick, kind = "") => el("button", { text, onclick, class: kind });
  const hint = text => el("p", { class: "small muted", text });
  const heading = text => el("h2", { text });
  const back = () => go("#/vocab/workshop");
  let closed = false, busy = false, timer, keyHandler;
  function clear() {
    clearInterval(timer);
    if (keyHandler) document.removeEventListener("keydown", keyHandler);
  }
  state.cleanups.push(() => { closed = true; clear(); });
  async function send(action, body, callback) {
    if (busy || closed) return;
    busy = true;
    try {
      const view = await api("POST", endpoint + "/" + action, body);
      if (!closed) callback(view);
    } catch (error) {
      if (!closed) {
        clear();
        root.replaceChildren(hint(error.message), btn("Return to practice", back));
      }
    } finally { busy = false; }
  }
  const start = (topic, seconds = 0, mode = "choose") => send("start", { topic, seconds, mode }, question);
  const history = hub.history;
  const bank = new Map(p.words.map(word => [word.ko, word]));
  function preview(scene) {
    const words = scene.words.map(ko => bank.get(ko)).filter(Boolean);
    if (!words.length) return null;
    return el("details", { class: "vw-preview" },
      el("summary", { text: "Study " + words.length + " words" }),
      ...words.map(word => el("div", { class:"spread" },
        el("div", {}, el("strong", { lang:"ko" }, word.ko, hanjaLabel(word.hanja)), hint(word.zh || word.en)),
        speakButton(word.ko, "▶ Listen"))),
      p.resume ? null : btn("Start guided word practice", () =>
        run("practice", "", words.map(w => w.ko), true, undefined, words.length)),
      hint("Guided practice counts toward your daily word goal."));
  }
  function tile(id, title, ko, intro, action) {
    const last = history.find(h => h.topic === id);
    return el("section", { class: "card vw-tile" }, vocabArt(id),
      el("div", { class: "vw-pad" },
        el("div", { class:"spread" }, el("small", { lang: "ko", text: ko }),
          btn("Edit pixels", () => openPixelEditor(id), "ghost vw-edit")),
        el("h3", { text: title }), hint(intro),
        last ? hint("Last result · " + last.hits + " / " + last.total) : null, action));
  }
  function home() {
    const length = el("select", { "aria-label": "Focus drill length" },
      ...[[0,"15 questions · no timer"], [60,"1 minute"], [180,"3 minutes"], [300,"5 minutes"]]
        .map(([value,text]) => el("option", { value: String(value), text })));
    const order = ["cafe","returns","hotel","lost","office","delivery","metro","menu","airport","salon"];
    hub.scenes.sort((a,b) => order.indexOf(a.id) - order.indexOf(b.id));
    root.replaceChildren(
      el("section", { class:"card spread vw-notebook" },
        el("div", {}, heading("Written corrections · " + hub.pending),
          hint("Missed answers stay here until you type them correctly. Practice up to 15 at a time.")),
        el("button", { text: "Write from memory", disabled: !hub.pending, onclick: () => start("corrections") })),
      el("div", { class:"spread" }, heading("Everyday situations"),
        btn("Jump to focus drills ↓", () => length.scrollIntoView({block:"center"}), "ghost")),
      hint("Choose or write a phrase for the blank. Rephrase asks for a different expression. Rebuild checks the original word order. Written answers use a list of accepted forms, so other natural answers may exist."),
      el("div", { class: "vw-grid" }, ...hub.scenes.map(s =>
        tile(s.id, s.title, s.ko, s.intro, el("div", { class:"vw-actions" }, preview(s), el("div", { class:"row" },
          btn("Fill blanks · " + s.count, () => start(s.id), "primary"),
          btn("Write", () => start(s.id, 0, "write")),
          s.rephrases ? btn("Rephrase · " + s.rephrases, () => start(s.id, 0, "rephrase")) : null,
          btn("Rebuild", () => start(s.id, 0, "rebuild"))))))),
      el("div", { class: "spread" }, heading("Focus drills"), length),
      hint("Stay on one topic. Timed drills run continuously for up to 60 questions, even if you leave the page."),
      el("div", { class: "vw-grid vw-focus" }, ...focusTopics.map(([id,name,ko,info]) =>
        tile(id,name,ko,info,btn("Start drill", () => start(id,Number(length.value)), "primary")))),
      heading("Recent practice"), hint("These scores are separate from your daily spelling goal."),
      el("div", { class: "card stack" }, history.length ? history.slice(0,7).map(h =>
        el("div", { class: "spread small" }, el("strong", { text: titles[h.topic] + (h.mode && h.mode !== "choose" ? " · " + h.mode : "") }),
          vocabTestTime(new Date(h.at * 1000).toISOString()),
          el("span", { text: (h.seconds ? h.seconds/60 + " min · " : "") + h.hits + " / " + h.total })))
        : hint("Your first result will appear here.")));
  }
  function summary(s) {
    clear();
    const words = s.words.filter(w => bank.has(w));
    const panel = el("section", { class:"card stack" }, heading(titles[s.topic]),
      el("strong", { text: s.total ? s.hits + " of " + s.total + " correct · " + vocabScore(s) : "No answers recorded" }),
      hint(s.pending + " questions in your corrections notebook."),
      el("div", { class:"row" }, btn("Back to practice", back),
        s.mode === "choose" && hub.scenes.some(scene => scene.id === s.topic) ?
          btn("Rebuild these lines", () => start(s.topic, 0, "rebuild")) : null,
        s.pending ? btn("Write corrections", () => start("corrections"), "primary") : null,
        words.length && !p.resume ? btn("Practice " + words.length + " related words",
          () => run("practice", "", words, true, undefined, words.length)) : null),
      words.length ? hint("Guided word practice counts toward your daily goal.") : null);
    root.replaceChildren(panel);
  }
  function question(view) {
    clear();
    const {item, token} = view;
    if (!item) return summary(view.summary);
    const finish = () => send("finish", {token}, v => summary(v.summary));
    if (view.remaining === 0) {
      root.replaceChildren(btn("View timed result", finish, "primary"));
      return;
    }
    const clock = el("strong");
    const prompt = el("h2", { lang:"ko", text:item.tiles ? "Rebuild the original line" : item.prompt });
    const options = el("div", { class:"vw-answers" });
    const feedback = el("div", { "aria-live":"polite" });
    const skip = btn("Show answer", () => submit("?"), "ghost");
    const aside = el("aside", { class:"card vw-aside" }, vocabArt(item.source),
      el("div", { class:"vw-pad" }, el("strong", { text:titles[item.source] }),
        ...item.board.map(line => el("p", { lang:"ko", text:line }))));
    const panel = el("section", { class:"card stack" },
      el("div", { class:"spread small" }, el("strong", { text:titles[view.topic] }),
        el("span", { text:(view.index + 1) + " / " + view.count + " · " + view.hits + " correct" }), clock),
      el("progress", { max:view.count, value:view.index, "aria-label":"Questions completed" }),
      item.objects ? el("div", { class:"vw-objects" }, ...Array.from({length:item.objects.count},
        () => el("span", { text:item.objects.icon }))) : null,
      item.swatch ? el("div", { class:"vw-chip", style:"background-color:" + item.swatch, role:"img", "aria-label":"Color sample" }) : null,
      prompt,
      item.given ? el("div", { class:"vw-given" },
        hint("Use another expression in the blank. Keep the meaning and tone."),
        el("strong", { lang:"ko", text:item.given })) : null,
      options, feedback, el("div", { class:"row" }, skip,
        btn(view.remaining == null ? "Save & leave" : "Leave · clock continues", () => go("#/vocab"), "ghost"),
        btn("End practice", finish, "ghost")));
    root.replaceChildren(el("div", { class:"vw-play" }, aside, panel));
    function submit(value) {
      send("answer", {token,value}, next => {
        if (next.retry) {
          feedback.replaceChildren(hint("That’s the given expression. Try a different one. Your score hasn’t changed."));
          return;
        }
        clear();
        if (!next.feedback) return summary(next.summary);
        const f = next.feedback;
        const move = btn("Next →", () => question(next), "primary");
        const note = el("div", { class:"vw-feedback stack" },
          el("strong", { text:(f.correct ? "Correct · " : "Answer · ") + f.answer }),
          el("div", { class:"row" },
            f.sentence !== item.prompt || next.remaining != null || next.summary
              ? el("span", { lang:"ko", text:f.sentence }) : null,
            speakButton(item.board.length ? f.sentence : f.answer,"▶ Listen")),
          f.hanja ? el("div", { class:"row", lang:"ko" }, f.ko, hanjaLabel(f.hanja)) : null,
          el("p", { lang:"zh", text:f.zh }), hint(f.tip),
          Object.keys(f.alternatives || {}).length ? el("div", { class:"vw-variants" },
            el("strong", { text:"Other ways to say it" }),
            el("p", { lang:"ko", text:"Model · " + f.original }),
            ...Object.entries(f.alternatives).map(([word,note]) =>
              el("div", {}, el("strong", { lang:"ko", text:word }), " · ", el("span", { lang:"zh", text:note }),
                speakButton(word, "▶")))) : null);
        if (next.remaining != null) {
          question(next);
          const slot = root.querySelector("[aria-live]");
          if (slot) slot.append(note);
          else root.append(note);
          return;
        }
        if (next.summary) {
          summary(next.summary);
          root.append(note);
          return;
        }
        // The server already advanced the saved cursor. Never submit this prompt twice.
        panel.replaceChildren(prompt, note, el("div", { class:"row" }, move, btn("Save & leave", () => go("#/vocab"), "ghost")));
        move.focus();
      });
    }
    if (item.tiles) {
      options.className = "stack";
      const line = el("div", { class:"row vw-line", lang:"ko" });
      const bank = el("div", { class:"row", lang:"ko" });
      const chosen = [];
      const check = btn("Check order", () => submit(chosen.map(i => item.tiles[i]).join(" ")), "primary");
      const tiles = item.tiles.map((text,i) => btn(text, () => {
        chosen.push(i);
        update();
      }));
      function update() {
        tiles.forEach((tile,i) => { tile.disabled = chosen.includes(i); });
        check.disabled = chosen.length !== tiles.length;
        line.replaceChildren(...chosen.map((i,index) => btn(item.tiles[i], () => {
          chosen.splice(index,1);
          update();
        })));
      }
      bank.append(...tiles);
      options.append(hint("Choose phrases in order. Tap a placed phrase to return it."), line, bank,
        el("div", { class:"row" }, check, btn("Clear", () => { chosen.length = 0; update(); })));
      update();
    } else if (item.options) {
      for (const [i, value] of item.options.entries()) {
        options.append(el("button", { lang:"ko", onclick:() => submit(value) },
          el("small", { text:i+1 }), value));
      }
      keyHandler = event => {
        if (!event.repeat && !event.metaKey && !event.ctrlKey && !event.altKey && /^[1-4]$/.test(event.key))
          submit(item.options[Number(event.key)-1]);
      };
      document.addEventListener("keydown", keyHandler);
    } else {
      const input = el("input", { lang:"ko", autocomplete:"off", placeholder:item.given ? "Another Korean expression" : "Type the missing Korean", "aria-label":"Korean answer" });
      const check = () => { if (input.value.trim()) submit(input.value); };
      input.addEventListener("keydown", e => { if (e.key === "Enter" && !e.isComposing) check(); });
      options.className = "row vw-typed";
      options.append(input, btn("Check", check, "primary"));
      requestAnimationFrame(() => { if (input.isConnected) input.focus(); });
    }
    if (view.remaining != null) {
      const end = Date.now() + view.remaining*1000;
      const tick = () => {
        const left = Math.max(0, Math.ceil((end-Date.now())/1000));
        clock.textContent = Math.floor(left/60) + ":" + String(left%60).padStart(2,"0");
        if (!left && !busy) finish();
      };
      tick();
      timer = setInterval(tick, 250);
    }
  }
  if (hub.active) question(hub.active);
  else home();
  return root;
}
