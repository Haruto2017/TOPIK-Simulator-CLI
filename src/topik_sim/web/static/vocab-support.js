"use strict";

function hanjaLabel(form) {
  return form ? el("span", { class:"vc-hanja", lang:"ko", title:"한자 · Hanja", text:form }) : null;
}

// Authored examples mark the inflected form with [brackets]. Never pass
// those markers to speech, or treat content as markup.
function vocabSupport(note) {
  if (!note || !(note.example || note.en || note.zh || note.related || note.contrast)) return null;
  const box = el("aside", { class: "vs-support", "aria-label": "Usage and related words" });
  if (note.example) {
    const parts = note.example.split(/\[([^\]]+)\]/g);
    const line = el("p", { lang: "ko", class: "vs-example" },
      ...parts.map((text, i) => i % 2 ? el("mark", { text }) : text));
    box.append(el("div", { class: "spread" }, line, speakButton(parts.join(""), "▶ Sentence")));
  }
  if (note.zh) box.append(el("p", { class: "small", lang: "zh", text: note.zh }));
  if (note.en) box.append(el("p", { class: "small", lang: "en", text: note.en }));
  if (note.related || note.contrast) {
    box.append(el("div", { class: "vs-compare" },
      note.related ? el("span", {}, "Compare · ", el("strong", { lang: "ko", text: note.related })) : null,
      note.contrast ? el("span", { lang: "zh", text: note.contrast }) : null));
  }
  return box;
}

const GUIDED_PHASES = {
  recognize: "Recognize",
  context: "Choose Korean",
  recall: "Write from memory",
  retry: "Reinforce",
};

function guidedTrack(phase, learning) {
  const keys = learning ? ["recognize", "context", "recall", "retry"] : ["recall", "recognize", "context", "retry"];
  const current = keys.indexOf(phase);
  return el("ol", { class: "vs-track", "aria-label": "Learning rounds" },
    ...keys.map((key, i) =>
      el("li", { "aria-current": current === i ? "step" : null, class: i < current ? "complete" : "" },
        el("b", { text: i < current ? "✓" : String(i + 1) }), GUIDED_PHASES[key])));
}
