// Экраны морского боя и сапёра. Правила считает сервер, здесь только показ и нажатия.
(() => {
const CSS = `
body.xg #bwrap, body.xg .player { display:none }
#xg { width:var(--bs); margin:0 auto; text-align:center }
#xg h4 { margin:8px 0 4px; font-size:14px; color:var(--hint) }
#xg .grid { display:grid; gap:2px; margin:0 auto; background:#1d4f73; padding:3px; border-radius:10px; user-select:none; -webkit-user-select:none; touch-action:manipulation }
#xg .c { aspect-ratio:1; border:0; padding:0; border-radius:4px; background:#3f8fc4; color:#fff; font-weight:800; font-size:calc(var(--bs)/22); display:flex; align-items:center; justify-content:center }
#xg .ship { background:#59636e } #xg .hit { background:#e8710a } #xg .sunk { background:#a11d1d } #xg .miss { background:#9cc7e4; color:#245 }
#xg .new { animation:xgpop .5s } @keyframes xgpop { 0% { transform:scale(1.5); filter:brightness(2) } 100% { transform:scale(1) } }
#xg .small { width:58%; font-size:10px } #xg .small .c { font-size:10px; border-radius:2px }
#xg .m .grid, #xg .grid.m { background:#666 } #xg .m .c { background:#b9c0c8; color:#123 } #xg .m .c.o { background:#eee } #xg .m .c.boom { background:#e33 }
#xg .row { display:flex; gap:8px; margin:8px 0 } #xg .row .btn { flex:1 }
#xg .tray { display:flex; flex-wrap:wrap; justify-content:center; align-items:flex-start; gap:10px; margin:10px 0; min-height:36px }
#xg .sh { display:flex; gap:2px; padding:5px; border:2px solid transparent; border-radius:8px; touch-action:none; cursor:pointer }
#xg .sh.v { flex-direction:column } #xg .sh.on { border-color:var(--btn); background:#2481cc33 }
#xg .sh i { width:24px; height:24px; border-radius:4px; background:#59636e }`;
const COLORS = ["", "#1565c0", "#2e7d32", "#c62828", "#4527a0", "#8d4a00", "#00838f", "#222", "#555"];
let pick = 0, draft = null, vert = false, box = null, flagMode = false, lastN = 0, timer = 0, busy = false, gid = null;

async function act(a) {
  if (busy || !G || G.status !== "active") return;
  busy = true;
  try { applyGame((await api("/api/chess/act", { id: G.id, a })).game); haptic(); }
  catch (e) { toast(e.message); }
  busy = false;
}
function grid(cols, n, paint, cls) {
  const g = el("div", "grid " + (cls || "")); g.style.gridTemplateColumns = `repeat(${cols},1fr)`;
  for (let i = 0; i < n; i++) { const c = el("button", "c"); paint(c, i); g.appendChild(c); }
  return g;
}
function button(parent, text, cls, fn) { const b = el("button", "btn " + cls, text); b.onclick = fn; parent.appendChild(b); }

// ручная расстановка: корабли по очереди (3, 2, 2, 1, 1, 1); касание ставит, касание по кораблю убирает
const FLEET = [3, 2, 2, 1, 1, 1];
function place() {
  const free = FLEET.map((_, k) => k).filter((k) => !draft.includes(k + 1));
  if (!free.includes(pick)) pick = free.length ? free[0] : -1;
  const put = (i, k) => {
    const x = i % 8, y = Math.floor(i / 8);
    const cells = Array.from({ length: FLEET[k] }, (_, n) => [x + (vert ? 0 : n), y + (vert ? n : 0)]);
    const ok = cells.every(([a, b]) => a < 8 && b < 8 && [-1, 0, 1].every((p) => [-1, 0, 1].every((q) => a + p < 0 || a + p > 7 || b + q < 0 || b + q > 7 || !draft[(b + q) * 8 + a + p])));
    if (!ok) return toast("Сюда не помещается: корабли не должны касаться.");
    cells.forEach(([a, b]) => { draft[b * 8 + a] = k + 1; }); haptic(); sync();
  };
  box.appendChild(el("h4", "", free.length ? "Выберите корабль внизу и нажмите на поле (или перетащите)" : "Все корабли на месте"));
  box.appendChild(grid(8, 64, (c, i) => {
    c.dataset.i = i;
    if (draft[i]) c.classList.add("ship");
    c.onclick = () => {
      if (draft[i]) { pick = draft[i] - 1; draft = draft.map((v) => (v === pick + 1 ? 0 : v)); return sync(); }
      if (pick >= 0) put(i, pick);
    };
  }));
  const tray = el("div", "tray"); box.appendChild(tray);
  free.forEach((k) => {
    const sh = el("div", "sh" + (vert ? " v" : "") + (k === pick ? " on" : ""));
    for (let n = 0; n < FLEET[k]; n++) sh.appendChild(el("i"));
    sh.onpointerdown = (ev) => { ev.preventDefault(); sh.setPointerCapture(ev.pointerId); };
    sh.onpointerup = (ev) => {
      const cell = document.elementFromPoint(ev.clientX, ev.clientY);
      pick = k;
      if (cell && cell.dataset.i != null) put(+cell.dataset.i, k); else sync();
    };
    tray.appendChild(sh);
  });
  const r = el("div", "row"); box.appendChild(r);
  button(r, vert ? "↕ Вертикально" : "↔ Горизонтально", "ghost", () => { vert = !vert; sync(); });
  button(r, "Отмена", "ghost", () => { draft = null; sync(); });
  if (!free.length) button(r, "Сохранить", "", async () => { const ships = draft; await act({ t: "place", ships }); draft = null; sync(); });
}
function sea(e) {
  const mine = G.you === "w" ? 1 : -1, last = e.last, fresh = last && last.n !== lastN;
  const at = (i, byMe) => fresh && (last.by === mine) === byMe && last.y * 8 + last.x === i;
  const mark = (c, v) => { if (v === 1) { c.classList.add("miss"); c.textContent = "•"; } if (v === 2) { c.classList.add("hit"); c.textContent = "🔥"; } if (v === 3) { c.classList.add("sunk"); c.textContent = "✖"; } };
  const own = (c, i) => { if (e.own[i]) c.classList.add("ship"); mark(c, e.enemy_shots[i]); if (at(i, false)) c.classList.add("new"); };
  if (e.phase !== "setup" || e.ready.me) draft = null;
  if (draft) return place();
  if (e.phase === "setup") {
    box.appendChild(el("h4", "", "🚢 Твой флот"));
    box.appendChild(grid(8, 64, own));
    if (e.ready.me) box.appendChild(el("h4", "", "Готово! Ждём соперника…"));
    else { const r = el("div", "row"); box.appendChild(r); button(r, "🎲 Переставить", "ghost", () => act({ t: "shuffle" })); button(r, "✅ Готов", "", () => act({ t: "ready" })); button(box, "✍️ Расставить самому", "ghost", () => { draft = Array(64).fill(0); sync(); }); }
    return;
  }
  const my = G.status === "active" && G.turn === G.you;
  box.appendChild(el("h4", "", `🎯 Радар · кораблей у соперника: ${e.left.opp}`));
  box.appendChild(grid(8, 64, (c, i) => {
    mark(c, e.radar[i]); if (e.enemy_ships && e.enemy_ships[i] && !e.radar[i]) c.classList.add("ship");
    if (at(i, true)) c.classList.add("new");
    c.onclick = () => { if (my && !e.radar[i]) act({ t: "shoot", x: i % 8, y: Math.floor(i / 8) }); };
  }));
  box.appendChild(el("h4", "", `🚢 Твой флот: ${e.left.me} · попаданий ${e.stat.me.hit}, промахов ${e.stat.me.miss}`));
  box.appendChild(grid(8, 64, own, "small"));
  if (fresh && last.res === "sunk") toast(last.by === mine ? "Корабль потоплен!" : "Ваш корабль потоплен");
}

function mines(e) {
  const wrap = el("div", "m"); box.appendChild(wrap);
  const head = el("h4"); wrap.appendChild(head);
  const t0 = Date.now() - e.time * 1000;
  const tick = () => { head.textContent = `💣 ${e.mines - e.flags}   ⏱ ${Math.floor(e.running ? (Date.now() - t0) / 1000 : e.time)} с   ${e.opened}/${e.safe}`; };
  tick(); if (e.running && G.status === "active") timer = setInterval(tick, 500);
  if (e.opp) wrap.appendChild(el("h4", "", `Соперник: открыто ${e.opp.opened}/${e.safe}` + (e.opp.status === "won" ? ` · прошёл за ${e.opp.time} с` : e.opp.status === "lost" ? " · подорвался" : "")));
  wrap.appendChild(grid(e.cols, e.cells.length, (c, i) => {
    const v = e.cells[i];
    if (v <= 8) { c.classList.add("o"); c.textContent = v || ""; c.style.color = COLORS[v]; }
    else c.textContent = { 10: "🚩", 11: "💣", 12: "💥", 13: "❌" }[v] || "";
    if (v === 12) c.classList.add("boom");
    let hold = 0, held = false;
    c.onpointerdown = () => { held = false; hold = setTimeout(() => { held = true; act({ t: "flag", i }); }, 450); };
    c.onpointerup = c.onpointerleave = c.onpointercancel = () => clearTimeout(hold);
    c.oncontextmenu = (ev) => ev.preventDefault();
    c.onclick = () => { if (!held && (v === 9 || v === 10) && (e.status === "idle" || e.status === "play")) act({ t: flagMode ? "flag" : "open", i }); };
  }));
  if (G.status === "active") { const r = el("div", "row"); wrap.appendChild(r); button(r, flagMode ? "🚩 Ставлю флажки" : "⛏ Открываю клетки", "ghost", () => { flagMode = !flagMode; sync(); }); }
}

function close() { clearInterval(timer); if (box) box.remove(); box = null; document.body.classList.remove("xg"); }
function sync() {
  if (!G || (G.kind !== "sea" && G.kind !== "mines")) return close();
  if (!$("xg-css")) { const s = el("style"); s.id = "xg-css"; s.textContent = CSS; document.head.appendChild(s); }
  clearInterval(timer);
  if (!box) { box = el("div"); box.id = "xg"; $("bwrap").before(box); }
  box.textContent = ""; document.body.classList.add("xg");
  if (gid !== G.id) { gid = G.id; draft = null; flagMode = false; lastN = G.eng && G.eng.last ? G.eng.last.n : 0; }
  if (G.status === "waiting" || !G.eng) return;
  if (G.kind === "sea") { sea(G.eng); lastN = G.eng.last ? G.eng.last.n : 0; if (G.status === "active" && G.eng.phase === "setup") $("status").textContent = "Расстановка кораблей"; }
  else { mines(G.eng); if (G.status === "active") $("status").textContent = G.mode === "solo" ? "Сапёр" : "Кто быстрее?"; }
}
window.Extra = { sync, close };
})();
