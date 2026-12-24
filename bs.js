// Дробовик: вид от первого лица. Правила на сервере, здесь сцена, анимации и звук.
(() => {
const NAMES = { glass: "Лупа", beer: "Пиво", cigs: "Сигареты", cuffs: "Наручники", saw: "Пила", phone: "Телефон", inverter: "Инвертор", adren: "Адреналин", pills: "Таблетки" };
const CSS = `body.bs #bwrap, body.bs .player { display:none }
#bs { position:relative; width:var(--bs); height:calc(100vh - 100px); max-height:760px; min-height:480px; margin:0 auto; overflow:hidden; border-radius:14px; color:#eee; user-select:none; background:radial-gradient(ellipse at 50% 18%,#3b3022,#0b0908 60%,#000) }
#bs div,#bs img { position:absolute } #bs .lamp { inset:0; background:radial-gradient(ellipse at 50% 30%,#ffd98a44,transparent 55%); animation:flick 4s infinite; pointer-events:none }
@keyframes flick { 0%,100%,48%,52% { opacity:1 } 50% { opacity:.45 } 73% { opacity:.8 } }
#bs .foe { left:50%; top:9%; width:34%; height:30%; translate:-50% 0; transition:.3s; filter:brightness(.6) } #bs .foe.on { filter:brightness(1.15) }
#bs .foe .h { left:27%; width:46%; height:50%; border-radius:48%; background:#241b17 } #bs .foe .h::before,#bs .foe .h::after { content:""; position:absolute; top:44%; width:13%; height:9%; border-radius:50%; background:#f4e7c0; box-shadow:0 0 10px #ffdf8a; left:22% } #bs .foe .h::after { left:64% }
#bs .foe .b { top:44%; width:100%; height:60%; border-radius:48% 48% 0 0; background:#1a1310 } #bs .foe.hurt { animation:hurt .5s } @keyframes hurt { 25% { translate:-62% 4px; filter:brightness(2) sepia(1) hue-rotate(-40deg) saturate(5) } 60% { translate:-42% 0 } }
#bs .table { left:-18%; right:-18%; top:36%; bottom:-4%; clip-path:polygon(24% 0,76% 0,100% 100%,0 100%); background:radial-gradient(ellipse at 50% 35%,#4b5c3d,#27331f 55%,#140f0a); border-top:6px solid #6b4a2a }
#bs .row { left:0; right:0; display:flex; justify-content:center; gap:2px; pointer-events:none } #bs .row img { position:static; object-fit:contain; pointer-events:auto; filter:drop-shadow(0 8px 4px #000a); transition:transform .15s }
#bs .row.o { top:39% } #bs .row.o img { width:10.5%; height:44px } #bs .row.m { bottom:11% } #bs .row.m img { width:12%; height:72px } #bs .row img:active { transform:translateY(-8px) scale(1.15) } #bs .row.steal img { animation:pulse .7s infinite alternate } @keyframes pulse { to { transform:translateY(-6px); filter:drop-shadow(0 0 8px #ffd34d) } }
#bs .gun { left:50%; top:62%; width:74%; translate:-50% -50%; transition:.5s cubic-bezier(.3,1.3,.5,1); cursor:pointer } #bs .gun img { position:static; width:100%; display:block; filter:brightness(1.35) drop-shadow(0 10px 6px #000c) }
#bs .gun.enemy { rotate:-90deg; top:68%; scale:.95 } #bs .gun.self { rotate:90deg; top:60%; scale:1.15 } #bs .gun.sawed img { clip-path:inset(0 17% 0 0) } #bs .gun.kick { animation:kick .35s } @keyframes kick { 30% { transform:translateX(-30px) rotate(-7deg) } } #bs .gun.pump { animation:pump .5s } @keyframes pump { 40% { transform:translateX(-18px) } 70% { transform:translateX(8px) } }
#bs .flash { left:100%; top:18%; width:90px; height:90px; translate:-25% -50%; border-radius:50%; background:radial-gradient(#fff,#ffd34d 30%,#ff6a0077 55%,transparent 70%); opacity:0; pointer-events:none } #bs .sawed .flash { left:83% } #bs .bang .flash { animation:fl .3s } @keyframes fl { 20% { opacity:1; scale:1.6 } }
#bs .red { inset:0; background:#b00; opacity:0; pointer-events:none } #bs .red.go { animation:red .9s } @keyframes red { 15% { opacity:.7 } }
#bs .dark { inset:0; background:#000; opacity:0; pointer-events:none } #bs .dark.go { animation:dk 1.4s } @keyframes dk { 40% { opacity:.92 } }
#bs .fly { z-index:5; height:110px; translate:-50% -50%; transition:all .5s; filter:drop-shadow(0 0 14px #ffd34d88) }
#bs .hp { font-size:15px; font-weight:700; text-shadow:0 0 6px #000; z-index:3 } #bs .hp.o { top:2%; left:0; right:0; text-align:center } #bs .hp.m { bottom:6%; left:0; right:0; text-align:center }
#bs .msg { left:4%; right:4%; top:51%; text-align:center; font-weight:800; font-size:16px; text-shadow:0 0 8px #000,0 0 3px #000; pointer-events:none; z-index:6 }
#bs .info { bottom:1%; left:0; right:0; text-align:center; font-size:12px; opacity:.8 }
#bs .room { left:0; top:0; width:100%; height:44%; object-fit:cover; object-position:50% 40%; transition:filter .3s; -webkit-mask-image:linear-gradient(#000 85%,transparent) } #bs .room.on { filter:brightness(1.3) } #bs .tint { opacity:0; pointer-events:none; -webkit-mask-image:radial-gradient(ellipse 21% 36% at 50% 72%,#000 60%,transparent); mask-image:radial-gradient(ellipse 21% 36% at 50% 72%,#000 60%,transparent); filter:sepia(1) saturate(6) hue-rotate(-45deg) brightness(.9) }
#bs .tint.hurt { animation:red2 1s } @keyframes red2 { 15%,55% { opacity:.85 } }
#bs .foe { display:none } #bs .table { left:0; right:0; top:40%; bottom:0; border:0; clip-path:polygon(8% 0,92% 0,99% 100%,1% 100%); background:#4a2c17 }
#bs .felt { left:0; right:0; top:40.8%; bottom:0; clip-path:polygon(9.5% 0,90.5% 0,97% 100%,3% 100%); background-size:cover; box-shadow:inset 0 0 60px #000 }
#bs .row { overflow:visible } #bs .row img { min-width:0; flex:0 1 auto } #bs .row.o { top:43%; left:14%; right:14% } #bs .row.m { left:6%; right:6%; bottom:19% }
#bs .eff { left:5%; right:5%; bottom:4.5%; font-size:12px; line-height:1.35; text-align:center; background:#000a; border-radius:10px; padding:4px 8px; z-index:4 } #bs .eff:empty { display:none }
#bs .hp.m { bottom:14.5% }
#bs .card { left:8%; right:8%; top:18%; max-height:66%; overflow:auto; display:none; flex-direction:column; align-items:center; gap:8px; padding:14px; border-radius:16px; background:#140e0af5; border:1px solid #c99a4a; z-index:9; text-align:center } #bs .card.on { display:flex }
#bs .card img { position:static; height:100px } #bs .card p { display:flex; gap:10px; align-items:center; margin:0; text-align:left; font-size:13px } #bs .card p img { width:44px; height:48px; object-fit:contain }
#bs .card button { font:inherit; font-weight:700; width:100%; padding:11px; border-radius:10px; border:1px solid #c99a4a; background:#3a2414; color:#f6e3c0; flex:none }
#bs .shell { left:48%; top:58%; width:44px; height:18px; border-radius:4px; z-index:4; transition:all .7s cubic-bezier(.4,0,.6,1.6); box-shadow:0 4px 6px #000a } #bs .shell::after { content:""; position:absolute; left:0; width:11px; height:100%; background:linear-gradient(#f4d27a,#8a6520); border-radius:4px 0 0 4px }
#bs .shell.live { background:linear-gradient(#fff,#bbb) } #bs .shell.blank { background:linear-gradient(#555,#111) } #bs .shell.down { left:70%; top:70%; rotate:220deg }
#bs .note { left:6%; right:6%; top:33%; text-align:center; font-weight:800; font-size:18px; background:#000d; border:1px solid #c99a4a; border-radius:12px; padding:10px; opacity:0; pointer-events:none; z-index:8 } #bs .note.on { opacity:1 }
#bs .aim { left:6%; right:6%; top:73%; display:none; gap:8px; z-index:7 } #bs .aim.on { display:flex } #bs .aim button { flex:1; font:inherit; font-weight:700; padding:13px 4px; border-radius:12px; border:1px solid #c99a4a; background:#1c130dee; color:#f6e3c0 }`;
const DESC = { glass: "показала патрон в стволе", beer: "выбрасывает патрон из ствола", cigs: "+1 заряд жизни", cuffs: "соперник пропускает следующий ход", saw: "следующий выстрел наносит двойной урон", phone: "подсказал один из следующих патронов", inverter: "боевой и холостой меняются местами", adren: "крадёт предмет соперника", pills: "риск: +2 или −1 жизнь" };
let eff = [], box, gid, seen, secretN, until = 0, timers = [], steal = false, busy = false, ac, buf = {};
const q = (s) => box.querySelector(s);
const later = (fn, ms) => timers.push(setTimeout(() => { if (box) fn(); }, ms));
function audio() {
  try {
    if (!ac) ac = new (window.AudioContext || window.webkitAudioContext)();
    ac.resume();
    ["shot", "click", "reload"].forEach((n) => { if (n in buf) return; buf[n] = null; fetch("/chess/snd/" + n + ".mp3").then((r) => r.arrayBuffer()).then((a) => ac.decodeAudioData(a, (b) => { buf[n] = b; })).catch(() => { delete buf[n]; }); });
  } catch (e) {}
}
function play(n, v = 1) { if (!ac || !buf[n]) return; const s = ac.createBufferSource(), g = ac.createGain(); s.buffer = buf[n]; g.gain.value = v; s.connect(g).connect(ac.destination); s.start(); }
function anim(sel, cls) { const n = q(sel); n.classList.remove(cls); void n.offsetWidth; n.classList.add(cls); }
async function act(a) {
  if (busy || Date.now() < until || G.status !== "active" || G.turn !== G.you) return;
  busy = true; q(".aim").classList.remove("on"); audio();
  try { applyGame((await api("/api/chess/act", { id: G.id, a })).game); } catch (e) { toast(e.message); }
  busy = false;
}
function build() {
  if (!$("bs-css")) { const s = el("style"); s.id = "bs-css"; s.textContent = CSS; document.head.appendChild(s); }
  box = el("div"); box.id = "bs";
  box.innerHTML = `<img class="room" src="${BSA.room}"><img class="room tint" src="${BSA.room}"><div class="foe"><div class="b"></div><div class="h"></div></div><div class="table"></div><div class="felt" style="background-image:url(${BSA.felt})"></div><div class="lamp"></div><div class="row o"></div>
<div class="gun"><img src="${BSA.gun}"><div class="flash"></div></div><div class="row m"></div><div class="hp o"></div><div class="hp m"></div><div class="info"></div><div class="eff"></div><div class="msg"></div>
<div class="aim"><button data-t="enemy">🎯 В соперника</button><button data-t="self">💀 В себя</button></div><div class="note"></div><div class="card"></div><div class="red"></div><div class="dark"></div>`;
  $("bwrap").before(box);
  box.addEventListener("pointerdown", audio);
  q(".gun").onclick = () => { if (G.turn === G.you && G.status === "active" && Date.now() >= until) q(".aim").classList.toggle("on"); };
  box.querySelectorAll("[data-t]").forEach((b) => { b.onclick = () => act({ t: "shoot", target: b.dataset.t }); });
}
function card(k, onUse, label) {
  const c = q(".card"); c.innerHTML = `<img src="${BSA[k]}"><b>${NAMES[k]}</b><span>${DESC[k]}</span>`;
  if (onUse) { const u = el("button", "", label || "Использовать"); u.onclick = () => { c.classList.remove("on"); onUse(); }; c.appendChild(u); }
  const x = el("button", "", "Закрыть"); x.onclick = () => c.classList.remove("on"); c.appendChild(x); c.classList.add("on");
}
function items(e) {
  [[".row.o", e.items.opp, false], [".row.m", e.items.me, true]].forEach(([sel, list, mine]) => {
    const row = q(sel); row.textContent = ""; row.classList.toggle("steal", !mine && steal);
    list.forEach((k) => {
      const i = el("img"); i.src = BSA[k]; i.alt = NAMES[k];
      const my = G.status === "active" && G.turn === G.you;
      i.onclick = () => {
        if (!mine) { if (steal && k !== "adren") card(k, () => { steal = false; act({ t: "use", item: "adren", steal: k }); }, "Украсть и использовать"); else card(k); return; }
        card(k, my && (() => { if (k === "adren") { steal = true; q(".msg").textContent = "Выберите предмет соперника"; items(e); } else act({ t: "use", item: k }); }));
      };
      row.appendChild(i);
    });
  });
}
function help() {
  const c = q(".card"); c.innerHTML = Object.keys(NAMES).map((k) => `<p><img src="${BSA[k]}"><span><b>${NAMES[k]}</b> — ${DESC[k]}</span></p>`).join("");
  const x = el("button", "", "Закрыть"); x.onclick = () => c.classList.remove("on"); c.appendChild(x); c.classList.add("on");
}
function shellDrop(shell) {
  const d = el("div", "shell " + (shell === "L" ? "live" : "blank")); box.appendChild(d);
  later(() => d.classList.add("down"), 30); later(() => d.remove(), 4000);
}
function note(text) { const n = q(".note"); n.textContent = text; n.classList.add("on"); clearTimeout(note.t); note.t = setTimeout(() => n.classList.remove("on"), 6000); }
function fly(item, mine, from) {
  if (item === "pills") {
    const p = el("img", "fly"); p.style.left = "50%"; p.style.top = "55%"; box.appendChild(p);
    ["pills", "pills1", "pill"].forEach((k, i) => later(() => { p.src = BSA[k]; p.style.height = k === "pill" ? "60px" : "150px"; }, i * 700));
    later(() => { p.style.top = mine ? "95%" : "28%"; p.style.opacity = 0; p.style.scale = .3; }, 2100); later(() => p.remove(), 2800); return;
  }
  const f = el("img", "fly"); if (!mine) f.style.height = "150px"; f.src = BSA[item]; f.style.left = "50%"; f.style.top = from || (mine ? "86%" : "41%"); box.appendChild(f);
  void f.offsetWidth; f.style.top = "55%";
  later(() => { f.style.top = mine ? "70%" : "30%"; f.style.rotate = item === "beer" || item === "adren" ? "-110deg" : item === "saw" ? "25deg" : "12deg"; }, 650);
  later(() => { f.style.opacity = 0; f.style.scale = .5; }, 1250); later(() => f.remove(), 1800);
}
// передёргивание: цевьё назад, виден патрон (белый - боевой, чёрный - холостой), потом пустой патронник и обратно
function pic(k) { q(".gun img").src = BSA[k]; }
function rack(shell) {
  play("reload"); anim(".gun", "pump"); shellDrop(shell); pic(shell === "L" ? "gunlive" : "gunblank");
  later(() => pic("gunopen"), 1000); later(() => pic("gun"), 1500);
}
let queue = 0;
function enqueue(x, mine) {
  const wait = Math.max(0, queue - Date.now()), len = x.t === "use" ? (x.item === "pills" || x.stolen === "pills" ? 3200 : 2200) : 4000;
  queue = Date.now() + wait + len; until = queue;
  later(() => event(x, mine), wait);
}
function event(x, mine) {
  const who = mine ? "Вы" : "Соперник", shellName = x.shell === "L" ? "боевой" : "холостой";
  eff.push(`${who}: ${x.t === "use" ? NAMES[x.stolen || x.item] + " — " + DESC[x.stolen || x.item] : ""}`);
  if (x.t !== "use") { eff.pop(); if (!(x.target === "self" && x.shell === "B") && !x.skipped) eff = []; }
  q(".eff").innerHTML = eff.join("<br>");
  if (x.t === "use") {
    const k = x.stolen || x.item;
    if (x.stolen) { fly("adren", mine); later(() => fly(k, mine, mine ? "41%" : "86%"), 500); } else fly(k, mine);
    q(".msg").textContent = `${who}: ${x.stolen ? "адреналин → " : ""}${NAMES[k]}` + (k === "beer" ? ` · выброшен ${shellName}` : "") + (x.heal ? ` · ${x.heal > 0 ? "+2" : "−1"} HP` : "") + (k === "inverter" ? " · патрон перевёрнут" : "");
    if (k === "beer") later(() => rack(x.shell), 600);
    if (k === "cuffs" || k === "saw") later(() => play("click", 1.5), 600);
    if (x.heal < 0) later(() => anim(mine ? ".red" : ".tint", mine ? "go" : "hurt"), 1100);
  } else {
    const atMe = mine === (x.target === "self"), gun = q(".gun");
    gun.classList.add(atMe ? "self" : "enemy"); gun.classList.toggle("sawed", !!x.sawed);
    q(".msg").textContent = who + (x.target === "self" ? " — в себя…" : mine ? " — в соперника…" : " — в вас…");
    later(() => {
      if (x.dmg) { play("shot"); anim(".gun", "bang"); anim(".gun", "kick"); if (atMe) anim(".red", "go"); else anim(".tint", "hurt"); haptic("err"); }
      else play("click", 1.5);
      q(".msg").textContent = (x.dmg ? `💥 Боевой! −${x.dmg}` : "Щёлк… холостой") + (x.skipped ? (mine ? " · соперник в наручниках" : " · вы в наручниках") : "");
    }, 900);
    later(() => { gun.classList.remove("self", "enemy", "kick", "bang", "sawed"); rack(x.shell); }, 2000);
  }
  if (x.round_won || x.reload) later(() => {
    anim(".dark", "go");
    q(".msg").textContent = (x.round_won ? (x.round_won === (G.you === "w" ? 1 : -1) ? "Раунд ваш! " : "Раунд за соперником. ") : "") + (x.reload ? `Заряжаю: боевых ${x.reload.live}, холостых ${x.reload.blank}` : "");
  }, 2100);
}
function sync() {
  if (!G || G.kind !== "buck") return close();
  if (!box) build();
  document.body.classList.add("bs");
  if (!$("bs-help")) { const b = el("button", "", "❓"); b.id = "bs-help"; b.style.cssText = "border:0;border-radius:14px;background:var(--card);font-size:16px;padding:5px 12px"; b.onclick = help; $("emo-btn").after(b); }
  if (gid !== G.id) { gid = G.id; seen = secretN = null; until = 0; timers.forEach(clearTimeout); timers = []; steal = false; eff = []; queue = 0; q(".eff").textContent = ""; q(".msg").textContent = ""; }
  const e = G.eng; if (!e || G.status === "waiting") return;
  const mine = G.you === "w" ? 1 : -1, x = e.last, n = x ? x.n : 0;
  if (seen !== null && n > seen) enqueue(x, x.by === mine);
  else if (seen === null) q(".msg").textContent = `Заряжено: боевых ${e.loaded.live}, холостых ${e.loaded.blank}. Нажмите на дробовик.`;
  seen = n;
  if (e.secret && e.secret.n !== secretN) { if (secretN !== null) later(() => { note(e.secret.text); if (e.secret.text.startsWith("Патрон в стволе")) { pic(e.secret.text.includes("боевой") ? "gunlive" : "gunblank"); later(() => pic("gun"), 4500); } }, 1400); secretN = e.secret.n; } else if (secretN === null) secretN = 0;
  items(e);
  const hp = (v) => "⚡".repeat(Math.max(0, v)) + "▫".repeat(e.max - Math.max(0, v));
  q(".hp.o").textContent = `${(G.you === "w" ? G.black : G.white) || "…"}  ${hp(e.hp.opp)}${e.cuffed === "opp" ? "  ⛓" : ""}`;
  q(".hp.m").textContent = `Вы ${hp(e.hp.me)}${e.cuffed === "me" ? "  ⛓" : ""}`;
  q(".info").textContent = `Раунд ${e.round} · счёт ${e.wins.me}:${e.wins.opp} · патронов ${e.left}${e.saw ? " · ствол спилен, урон ×2" : ""}`;
  q(".foe").classList.toggle("on", G.status === "active" && G.turn !== G.you);
  if (!q(".gun").classList.contains("enemy") && !q(".gun").classList.contains("self")) q(".gun").classList.toggle("sawed", e.saw);
}
function close() { timers.forEach(clearTimeout); timers = []; if ($("bs-help")) $("bs-help").remove(); if (box) box.remove(); box = null; gid = null; document.body.classList.remove("bs"); }
window.BS = { sync, close };
})();
