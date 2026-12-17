"use strict";

// Store only painted pixels so the original art remains editable in source.
function pixelEditKey(id) { return "vocab.pixels.v1." + id; }

function applyPixelEdits(canvas, id) {
  let changes;
  try { changes = JSON.parse(localStorage.getItem(pixelEditKey(id))); }
  catch { return; }
  if (!Array.isArray(changes)) return;
  const ctx = canvas.getContext("2d");
  for (const pair of changes) {
    if (!Array.isArray(pair)) continue;
    const [index, color] = pair;
    if (!Number.isInteger(index) || index < 0 || index >= canvas.width * canvas.height ||
        typeof color !== "string" || !/^#[a-f0-9]{6}$/i.test(color)) continue;
    ctx.fillStyle = color;
    ctx.fillRect(index % canvas.width, Math.floor(index / canvas.width), 1, 1);
  }
}

function openPixelEditor(id) {
  const base = vocabArt(id, true);
  const canvas = vocabArt(id);
  const { width, height } = canvas;
  const ctx = canvas.getContext("2d");
  const snapshot = () => ctx.getImageData(0, 0, width, height);
  const original = base.getContext("2d").getImageData(0, 0, width, height);
  const palette = ["#293955","#427abd","#acd9ef","#fff9e3","#428e79","#91c78d",
    "#ffc561","#ec9358","#bd805b","#865454","#cf936c","#98b2c7"];
  const picker = el("input", { type:"color", value:palette[0], "aria-label":"Pencil color" });
  const status = el("span", { role:"status", class:"small" });
  const history = [];
  const undo = el("button", { text:"Undo", disabled:true, onclick:() => {
    if (history.length) ctx.putImageData(history.pop(), 0, 0);
    undo.disabled = !history.length;
  } });
  function remember() {
    if (history.length === 40) history.shift();
    history.push(snapshot());
    undo.disabled = false;
  }
  const cursor = el("span", { class:"vp-cursor" });
  let x = 0, y = 0, pointer = null;
  function position(a, b) {
    x = Math.max(0, Math.min(width - 1, a));
    y = Math.max(0, Math.min(height - 1, b));
    cursor.style.left = x * 100 / width + "%";
    cursor.style.top = y * 100 / height + "%";
  }
  function paint(a, b) {
    ctx.fillStyle = picker.value;
    ctx.fillRect(a, b, 1, 1);
  }
  function stroke(e) {
    const box = canvas.getBoundingClientRect();
    const a = x, b = y;
    position(Math.floor((e.clientX - box.left) * width / box.width),
      Math.floor((e.clientY - box.top) * height / box.height));
    const n = Math.max(Math.abs(x-a), Math.abs(y-b));
    if (e.type === "pointerdown" || !n) paint(x, y);
    else for (let i = 1; i <= n; i++)
      paint(Math.round(a+(x-a)*i/n), Math.round(b+(y-b)*i/n));
  }
  canvas.addEventListener("pointerdown", e => {
    if (e.button !== 0 || pointer !== null) return;
    pointer = e.pointerId;
    canvas.setPointerCapture(pointer);
    remember();
    stroke(e);
  });
  canvas.addEventListener("pointermove", e => { if (e.pointerId === pointer) stroke(e); });
  canvas.addEventListener("lostpointercapture", e => { if (e.pointerId === pointer) pointer = null; });
  canvas.tabIndex = 0;
  canvas.setAttribute("role", "application");
  canvas.setAttribute("aria-label","Drawing area. Arrow keys move, Space draws.");
  canvas.addEventListener("keydown", e => {
    if (e.key === " ") { remember(); paint(x, y); }
    else if (e.key === "ArrowLeft") position(x-1,y);
    else if (e.key === "ArrowRight") position(x+1,y);
    else if (e.key === "ArrowUp") position(x,y-1);
    else if (e.key === "ArrowDown") position(x,y+1);
    else return;
    e.preventDefault();
    status.textContent = "Pixel " + (x+1) + ", " + (y+1);
  });
  function save() {
    const current = snapshot().data, edits = [];
    for (let i = 0; i < current.length; i += 4) {
      const rgb = current.subarray(i,i+3);
      if (rgb.some((v,k) => v !== original.data[i+k]))
        edits.push([i/4, "#" + Array.from(rgb, v => v.toString(16).padStart(2,"0")).join("")]);
    }
    try {
      if (edits.length) localStorage.setItem(pixelEditKey(id), JSON.stringify(edits));
      else localStorage.removeItem(pixelEditKey(id));
    } catch {
      status.textContent = "Browser storage unavailable. Download your PNG to keep this drawing.";
      return;
    }
    for (const other of document.querySelectorAll("canvas[data-scene]"))
      if (other.dataset.scene === id) other.getContext("2d").drawImage(canvas, 0, 0);
    dialog.close();
  }
  const dialog = el("dialog", { class:"vp-editor", "aria-label":"Pixel editor" },
    el("div", { class:"stack" },
      el("div", { class:"spread" }, el("strong", { text:"Pixel editor · " + width + " × " + height }),
        el("button", { text:"Cancel", onclick:() => dialog.close() })),
      el("div", { class:"row" }, ...palette.map(color => el("button", { class:"vp-color",
        "aria-label":"Use " + color, style:"background:" + color, onclick:() => { picker.value = color; } })), picker),
      el("div", { class:"vp-frame" }, canvas, cursor),
      el("small", { text:"Drag to draw, or use arrow keys and Space. Saved changes stay in this browser." }),
      el("div", { class:"row" }, undo,
        el("button", { text:"Reset", onclick:() => { remember(); ctx.putImageData(original,0,0); } }),
        el("button", { text:"Download PNG", onclick:() =>
          el("a", { download:id + ".png", href:canvas.toDataURL("image/png") }).click() }),
        el("button", { text:"Save artwork", class:"primary", onclick:save }), status)));
  dialog.addEventListener("close", () => dialog.remove(), { once:true });
  document.body.append(dialog);
  dialog.showModal();
}
