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
#xg .sea { display:grid; grid-template:14px auto / 14px 1fr; width:100% } #xg .sea.small { width:64%; margin:0 auto }
#xg .sea .top { grid-column:2; display:grid; grid-template-columns:repeat(10,1fr) } #xg .sea .left { display:grid; grid-template-rows:repeat(10,1fr) } #xg .sea b { font-size:10px; display:flex; align-items:center; justify-content:center }
#xg .sea .f { position:relative; aspect-ratio:1 } #xg .sea .grid { position:absolute; inset:0; gap:0; padding:0; border-radius:0; grid-template-rows:repeat(10,1fr) }
#xg .sea .c { position:relative; aspect-ratio:auto; background:transparent; border:1px solid #06294f; border-radius:0 } #xg .sea .sp { position:absolute; object-fit:fill; padding:1px; box-sizing:border-box; pointer-events:none }
#xg .sea .c.hit::before, #xg .sea .c.hit::after, #xg .sea .c.miss::before, #xg .sea .c.miss::after { content:""; position:absolute; z-index:2; left:8%; top:44%; width:84%; height:13%; border-radius:3px; background:#b30f12; rotate:45deg } #xg .sea .c::after { rotate:-45deg !important }
#xg .sea .c.miss::before, #xg .sea .c.miss::after { background:#dcefff99; height:9% }
#xg .sea .ring { position:absolute; border:2px dashed #fff; box-sizing:border-box; pointer-events:none }
#xg .sea .sp.dead { filter:grayscale(1) brightness(.62) } #xg .sea .cross { animation:fadein .8s both; position:absolute; width:10%; height:10%; z-index:2; pointer-events:none; background:linear-gradient(45deg,transparent 44%,#c4151a 44% 56%,transparent 56%),linear-gradient(-45deg,transparent 44%,#c4151a 44% 56%,transparent 56%) }
#xg .sea .fire { position:absolute; width:10%; height:10%; pointer-events:none; z-index:3; transition:opacity .9s } #xg .sea .fire.out { opacity:0 }
#xg .sea .fire img { position:absolute; left:12%; bottom:18%; width:76%; transform-origin:50% 100%; animation:flick .38s var(--d) infinite alternate ease-in-out } @keyframes fadein { from { opacity:0 } } @keyframes flick { from { transform:scale(.9,1) skewX(4deg) } to { transform:scale(1,1.22) skewX(-5deg) } }
#xg .sea .fire u { position:absolute; left:20%; top:5%; width:70%; height:70%; border-radius:50%; background:radial-gradient(#111d,#1110 70%); animation:puff 1.8s var(--d) infinite linear } #xg .sea .fire u+u { animation-delay:-1s } @keyframes puff { from { transform:translate(0,0) scale(.5); opacity:.9 } to { transform:translate(30%,-90%) scale(1.5); opacity:0 } }
#xg .sea .blast { position:absolute; width:10%; z-index:4; pointer-events:none; animation:blast .9s ease-out both } @keyframes blast { 0% { transform:scale(.3) } 35% { transform:scale(3.4); filter:brightness(1.6) } 100% { transform:scale(2.6); opacity:0 } }
#xg .sea .nofire { position:absolute; width:10%; height:10%; pointer-events:none; z-index:3; background:radial-gradient(circle at 50% 65%,#fff6a0 0 14%,#ff9a1f 30%,#d62b0088 48%,transparent 68%),radial-gradient(circle at 40% 25%,#222a 0 25%,transparent 55%); animation:burn .45s infinite alternate }
@keyframes burn { to { transform:scale(1.18,1.3) translateY(-8%) } } #xg .sea .fire.boom { animation:boom 1s ease-out, burn .45s 1s infinite alternate } @keyframes boom { 0% { transform:scale(0) } 35% { transform:scale(4); filter:brightness(2.2) } 100% { transform:scale(1) } }
#xg .row { display:flex; gap:8px; margin:8px 0 } #xg .row .btn { flex:1 }
#xg .vp { position:relative; height:38vh; min-height:220px; overflow:hidden; border-radius:14px; background:#1f6b45; touch-action:none; cursor:grab }
#xg .table { position:absolute; left:50%; top:50%; width:max-content; display:flex; flex-wrap:wrap; gap:3px; flex-direction:column; justify-content:center; align-items:stretch; color:#fff }
#xg .line { display:flex; gap:2px; align-items:center } #xg .line.back { flex-direction:row-reverse } #xg .line.one { justify-content:center }
#xg .hand { display:flex; flex-wrap:wrap; gap:6px; justify-content:center }
#xg .dm { display:flex; gap:2px; padding:2px; border:0; border-radius:5px; background:#f7f2e4; box-shadow:0 2px 3px #0007 } #xg .dm.v { flex-direction:column }
#xg .dm span { display:grid; grid-template-columns:repeat(3,5px); grid-auto-rows:5px; gap:1px; padding:2px } #xg .dm i.on { background:#111; border-radius:50% }
#xg .dm span + span { border-left:1px solid #999 } #xg .dm.v span + span { border-left:0; border-top:1px solid #999 }
#xg .hand .dm span { grid-template-columns:repeat(3,8px); grid-auto-rows:8px } #xg .dm.dim { opacity:.55 } #xg .dm.sel { outline:3px solid var(--btn); translate:0 -6px }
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

// ручная расстановка: корабли по очереди (4, 3, 3, 2, 2, 2, 1, 1, 1, 1); касание ставит, касание по кораблю убирает
const FLEET = [4, 3, 3, 2, 2, 2, 1, 1, 1, 1];
function place() {
  const free = FLEET.map((_, k) => k).filter((k) => !draft.includes(k + 1));
  if (!free.includes(pick)) pick = free.length ? free[0] : -1;
  const put = (i, k) => {
    const x = i % 10, y = Math.floor(i / 10);
    const cells = Array.from({ length: FLEET[k] }, (_, n) => [x + (vert ? 0 : n), y + (vert ? n : 0)]);
    const ok = cells.every(([a, b]) => a < 10 && b < 10 && [-1, 0, 1].every((p) => [-1, 0, 1].every((q) => a + p < 0 || a + p > 9 || b + q < 0 || b + q > 9 || !draft[(b + q) * 10 + a + p])));
    if (!ok) return toast("Сюда не помещается: корабли не должны касаться.");
    cells.forEach(([a, b]) => { draft[b * 10 + a] = k + 1; }); haptic(); sync();
  };
  box.appendChild(el("h4", "", free.length ? "Выберите корабль внизу и нажмите на поле (или перетащите)" : "Все корабли на месте"));
  box.appendChild(grid(10, 100, (c, i) => {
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
// поле с водой, буквами и цифрами; корабли - картинки строго по клеткам
const sunkAt = new Map(), BURN = 7000;     // после уничтожения корабль горит 7 секунд, потом остаётся серым
function age(cells, boom) {
  const key = G.id + ":" + cells.join(",");
  if (!sunkAt.has(key)) sunkAt.set(key, cells.includes(boom) ? Date.now() : 0);
  return Date.now() - sunkAt.get(key);
}
function board(node, ships, wrecks, boom) {
  const w = el("div", "sea"), top = el("div", "top"), left = el("div", "left"), f = el("div", "f");
  [..."АБВГДЕЖЗИК"].forEach((c) => top.appendChild(el("b", "", c))); for (let i = 1; i <= 10; i++) left.appendChild(el("b", "", i));
  node.style.background = `url(${BSA.water})`; f.appendChild(node);
  ships.forEach((cells) => {
    const x = cells[0] % 10, y = Math.floor(cells[0] / 10), v = cells.length > 1 && cells[1] - cells[0] === 10, n = cells.length;
    const im = el("img", "sp"); im.src = BSA[(v ? "vship" : "ship") + n];
    im.style.cssText = `left:${x * 10}%;top:${y * 10}%;width:${v ? 10 : n * 10}%;height:${v ? n * 10 : 10}%`; f.appendChild(im);
  });
  wrecks.forEach((cells) => {
    const xs = cells.map((c) => c % 10), ys = cells.map((c) => Math.floor(c / 10)), x0 = Math.max(0, Math.min(...xs) - 1), y0 = Math.max(0, Math.min(...ys) - 1);
    const o = el("div", "ring"); o.style.cssText = `left:${x0 * 10}%;top:${y0 * 10}%;width:${(Math.min(9, Math.max(...xs) + 1) - x0 + 1) * 10}%;height:${(Math.min(9, Math.max(...ys) + 1) - y0 + 1) * 10}%`; f.appendChild(o);
    const t = age(cells, boom), at = (n, c) => { n.style.left = (c % 10) * 10 + "%"; n.style.top = Math.floor(c / 10) * 10 + "%"; f.appendChild(n); return n; };
    cells.forEach((c) => { at(el("div", "cross"), c).style.animationDelay = Math.max(0, BURN - age(cells, boom) - 900) + "ms"; });
    [...f.querySelectorAll(".sp")].forEach((im) => { if (parseInt(im.style.left) === (cells[0] % 10) * 10 && parseInt(im.style.top) === Math.floor(cells[0] / 10) * 10) im.classList.add("dead"); });
    if (t >= BURN) return;
    cells.forEach((c, i) => {
      const p = at(el("div", "fire"), c); p.innerHTML = `<u></u><u></u><img src="${BSA.flame}">`;
      p.style.setProperty("--d", -(i * .23 + .1) + "s"); setTimeout(() => p.classList.add("out"), BURN - t - 900); setTimeout(() => p.remove(), BURN - t);
    });
    if (t < 900) { const b = el("img", "blast"); b.src = BSA.boom; const mid = cells[Math.floor(cells.length / 2)]; b.style.animationDelay = -t + "ms"; at(b, mid); setTimeout(() => b.remove(), 900 - t); }
  });
  w.append(top, left, f); return w;
}
const shipsOf = (g) => [...new Set(g.filter(Boolean))].map((id) => g.map((v, i) => (v === id ? i : -1)).filter((i) => i >= 0));
function sea(e) {
  const mine = G.you === "w" ? 1 : -1, last = e.last, fresh = last && last.n !== lastN;
  const at = (i, byMe) => fresh && (last.by === mine) === byMe && last.y * 10 + last.x === i;
  const mark = (c, v) => { if (v) c.classList.add(v === 1 ? "miss" : v === 2 ? "hit" : "sunk"); };    // у уничтоженного крестик один, поверх корабля
  const own = (c, i) => { mark(c, e.enemy_shots[i]); if (at(i, false)) c.classList.add("new"); };
  if (e.phase !== "setup" || e.ready.me) draft = null;
  if (draft) return place();
  const mineShips = shipsOf(e.own), myWrecks = mineShips.filter((s) => s.every((i) => e.enemy_shots[i] === 3)), cell = fresh ? last.y * 10 + last.x : -1;
  if (e.phase === "setup") {
    box.appendChild(el("h4", "", "🚢 Твой флот"));
    box.appendChild(board(grid(10, 100, own), mineShips, [], -1));
    if (e.ready.me) box.appendChild(el("h4", "", "Готово! Ждём соперника…"));
    else { const r = el("div", "row"); box.appendChild(r); button(r, "🎲 Переставить", "ghost", () => act({ t: "shuffle" })); button(r, "✅ Готов", "", () => act({ t: "ready" })); button(box, "✍️ Расставить самому", "ghost", () => { draft = Array(100).fill(0); sync(); }); }
    return;
  }
  const my = G.status === "active" && G.turn === G.you;
  box.appendChild(el("h4", "", `🎯 Радар · кораблей у соперника: ${e.left.opp}`));
  box.appendChild(board(grid(10, 100, (c, i) => {
    mark(c, e.radar[i]);
    if (at(i, true)) c.classList.add("new");
    c.onclick = () => { if (my && !e.radar[i]) act({ t: "shoot", x: i % 10, y: Math.floor(i / 10) }); };
  }), e.enemy_ships ? shipsOf(e.enemy_ships) : e.wrecks, e.wrecks, last && last.by === mine ? cell : -1));
  box.appendChild(el("h4", "", `🚢 Твой флот: ${e.left.me} · попаданий ${e.stat.me.hit}, промахов ${e.stat.me.miss}`));
  const mini = board(grid(10, 100, own), mineShips, myWrecks, last && last.by !== mine ? cell : -1); mini.classList.add("small"); box.appendChild(mini);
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

const DOTS = [[], [4], [0, 8], [0, 4, 8], [0, 2, 6, 8], [0, 2, 4, 6, 8], [0, 2, 3, 5, 6, 8]];
function bone(a, b, vert) {
  const d = el("button", "dm" + (vert ? " v" : ""));
  [a, b].forEach((n) => { const h = el("span"); for (let i = 0; i < 9; i++) h.appendChild(el("i", DOTS[n].includes(i) ? "on" : "")); d.appendChild(h); });
  return d;
}
let chosen = -1;
// стол можно двигать пальцем и менять масштаб двумя пальцами или кнопками; «⤢» показывает всё
let cam = { key: "", s: 1, x: 0, y: 0, auto: true };
function camera(vp, table, key, parent) {
  if (cam.key !== key) cam = { key, s: 1, x: 0, y: 0, auto: true };
  const draw = () => { table.style.transform = `translate(-50%, -50%) translate(${cam.x}px, ${cam.y}px) scale(${cam.s})`; };
  const fit = () => { cam.auto = true; cam.x = cam.y = 0; cam.s = Math.min(1.5, (vp.clientWidth - 16) / table.offsetWidth, (vp.clientHeight - 16) / table.offsetHeight) || 1; draw(); };
  const zoom = (k) => { const s = Math.max(.15, Math.min(3, cam.s * k)); cam.x *= s / cam.s; cam.y *= s / cam.s; cam.s = s; cam.auto = false; draw(); };
  const pts = new Map();
  const gap = () => { const [a, b] = [...pts.values()]; return Math.hypot(a.x - b.x, a.y - b.y); };
  vp.onpointerdown = (ev) => { pts.set(ev.pointerId, { x: ev.clientX, y: ev.clientY }); vp.setPointerCapture(ev.pointerId); };
  vp.onpointermove = (ev) => {
    const p = pts.get(ev.pointerId); if (!p) return;
    const before = pts.size === 2 ? gap() : 0, dx = ev.clientX - p.x, dy = ev.clientY - p.y;
    p.x = ev.clientX; p.y = ev.clientY;
    if (before) zoom(gap() / before);
    else { cam.x += dx; cam.y += dy; cam.auto = false; draw(); }
  };
  vp.onpointerup = vp.onpointercancel = (ev) => pts.delete(ev.pointerId);
  const r = el("div", "row"); parent.appendChild(r);
  button(r, "➖", "ghost", () => zoom(.8)); button(r, "⤢ Всё поле", "ghost", fit); button(r, "➕", "ghost", () => zoom(1.25));
  requestAnimationFrame(() => (cam.auto ? fit() : draw()));
}
function domino(e) {
  const my = G.status === "active" && G.turn === G.you;
  box.appendChild(el("h4", "", `Соперник: ${e.opp} кост. · Базар: ${e.bone}`));
  if (e.score) {
    box.appendChild(el("h4", "", `Раунд ${e.round} · Вы ${e.score.me} : ${e.score.opp} Соперник (до ${e.target})`));
    const r = e.result; if (r) box.appendChild(el("h4", "", `Раунд ${r.round}: ${r.fish ? "рыба, " : ""}${!r.winner ? "ничья" : (r.mine ? "вам" : "сопернику") + " +" + r.points}`));
  }
  const vp = el("div", "vp"), table = el("div", "table"); vp.appendChild(table); box.appendChild(vp);
  // одна прямая цепочка: влево и вправо без переносов, длинную можно двигать и масштабировать
  const line = el("div", "line");
  e.chain.forEach(([a, b]) => line.appendChild(bone(a, b, a === b)));
  if (e.chain.length) table.appendChild(line);
  if (!e.chain.length) table.appendChild(el("span", "", "Стол пуст"));
  camera(vp, table, G.id + ":" + (e.round || 1), box);
  if (e.opp_hand && G.status === "over") { box.appendChild(el("h4", "", "Кости соперника")); const o = el("div", "hand"); e.opp_hand.forEach(([a, b]) => o.appendChild(bone(a, b, true))); box.appendChild(o); }
  box.appendChild(el("h4", "", "Ваши кости"));
  const hand = el("div", "hand"); box.appendChild(hand);
  if (!my) chosen = -1;
  e.hand.forEach(([a, b], i) => {
    const d = bone(a, b, true), can = my && e.ends[i].length;
    if (i === chosen) d.classList.add("sel");
    d.onclick = () => {
      if (!my) return;
      if (!can) return toast("Эта кость не подходит.");
      if (e.ends[i].length === 1 || e.chain[0][0] === e.chain[e.chain.length - 1][1]) { chosen = -1; act({ t: "play", i, end: e.ends[i][e.ends[i].length - 1] }); }
      else { chosen = i; sync(); }
    };
    hand.appendChild(d);
  });
  const r = el("div", "row"); box.appendChild(r);
  if (my && chosen >= 0) ["l", "r"].forEach((end) => button(r, end === "l" ? "⬅ В начало" : "В конец ➡", "", () => { const i = chosen; chosen = -1; act({ t: "play", i, end }); }));
  else if (my && e.bone) button(r, "Взять из базара", "", () => act({ t: "draw" }));
  else if (my && !e.ends.some((x) => x.length)) button(r, "Пропустить ход", "", () => act({ t: "pass" }));
}

function close() { clearInterval(timer); if (box) box.remove(); box = null; document.body.classList.remove("xg"); }
function sync() {
  if (!G || !["sea", "mines", "domino", "dom101"].includes(G.kind)) return close();
  if (!$("xg-css")) { const s = el("style"); s.id = "xg-css"; s.textContent = CSS; document.head.appendChild(s); }
  clearInterval(timer);
  if (!box) { box = el("div"); box.id = "xg"; $("bwrap").before(box); }
  box.textContent = ""; document.body.classList.add("xg");
  if (gid !== G.id) { gid = G.id; draft = null; flagMode = false; lastN = G.eng && G.eng.last ? G.eng.last.n : 0; }
  if (G.status === "waiting" || !G.eng) return;
  if (G.kind === "sea") { sea(G.eng); lastN = G.eng.last ? G.eng.last.n : 0; if (G.status === "active" && G.eng.phase === "setup") $("status").textContent = "Расстановка кораблей"; }
  else if (G.kind === "domino" || G.kind === "dom101") domino(G.eng);
  else { mines(G.eng); if (G.status === "active") $("status").textContent = G.mode === "solo" ? "Сапёр" : "Кто быстрее?"; }
}
window.Extra = { sync, close };
})();
