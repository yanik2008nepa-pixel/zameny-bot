// Дробовик: вид от первого лица. Правила на сервере, здесь сцена, анимации и звук.
(() => {
const NAMES = { glass: "Лупа", beer: "Пиво", cigs: "Сигареты", cuffs: "Наручники", saw: "Пила", phone: "Телефон", inverter: "Инвертор", adren: "Адреналин", pills: "Таблетки" };
const CSS = `body.bs #bwrap, body.bs .player { display:none }
#bs { position:relative; width:var(--bs); height:calc(var(--tg-viewport-stable-height,100vh) - 180px); max-height:760px; min-height:430px; margin:0 auto; overflow:hidden; border-radius:14px; color:#eee; user-select:none; background:radial-gradient(ellipse at 50% 18%,#3b3022,#0b0908 60%,#000) }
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
body.bs #actions { display:flex; gap:8px } body.bs #actions .btn { flex:1 }
#bs .table { left:-18%; right:-18%; clip-path:polygon(22.8% 0,77.2% 0,100% 100%,0 100%); background:linear-gradient(90deg,#2a160a,#6b4426 25%,#7a5030 50%,#6b4426 75%,#2a160a) }
#bs .felt { left:-18%; right:-18%; top:40.9%; clip-path:polygon(23.6% 0,76.4% 0,97.6% 100%,2.4% 100%); box-shadow:none }
#bs .felt::after { content:""; position:absolute; inset:0; background:radial-gradient(ellipse at 50% 30%,#3f5a33aa,#22331ecc 45%,#0b110af2 90%) }
#bs .row.m { left:4%; right:4%; bottom:8.5% } #bs .hp.m { bottom:4% } #bs .info { bottom:1% } #bs .eff { top:69%; bottom:auto; left:35%; right:3%; max-height:10%; overflow:hidden; font-size:11px }
#bs .clock { left:4%; top:69%; width:27%; padding:4px 0 5px; text-align:center; border-radius:8px; background:linear-gradient(#3a3a3a,#111); border:2px solid #555; box-shadow:0 6px 8px #000a; transform:perspective(200px) rotateX(18deg); z-index:3 }
#bs .clock small { display:block; font-size:10px; letter-spacing:2px; color:#bbb } #bs .clock b { display:block; margin:2px 7px 0; border-radius:4px; background:#160303; color:#ff3b30; font:700 26px/1.25 monospace; text-shadow:0 0 8px #ff3b30 }
#bs .card p i { display:block; flex:none; width:44px; height:18px; border-radius:4px; border-left:11px solid #c9a23f; background:linear-gradient(#fff,#bbb) } #bs .card p i.k { background:linear-gradient(#555,#111) }
#bs .row.o { justify-content:space-evenly; gap:0; top:42% } #bs .row.o img { width:10%; height:44px }
#bs .row.m { justify-content:space-evenly; gap:0; left:3%; right:3%; bottom:8.5% } #bs .row.m img { width:10.8%; height:64px }
#bs .gun { top:61% } #bs .msg { top:49.6%; font-size:13px; line-height:1.3 } #bs .eff { top:66.5%; max-height:8.5% } #bs .clock { top:66% }
#bs .hp.m { bottom:3.5% } #bs .info { bottom:.6% }
#bs-msg { width:var(--bs); margin:6px auto; min-height:36px; text-align:center; font-weight:700; font-size:14px; line-height:1.3 }
#bs .clock { left:4%; top:65%; width:28%; padding:3px; border-radius:9px; background:#857d7d; border:0; transform:perspective(200px) rotateX(14deg) }
#bs .clock::after { content:""; position:absolute; left:30%; width:40%; top:100%; height:6px; background:#565252; border-radius:0 0 3px 3px }
#bs .clock small { background:#0c0c0c; border-radius:6px 6px 0 0; padding-top:3px; color:#9ccf7c; letter-spacing:1px } #bs .clock b { margin:0; border-radius:0 0 6px 6px; background:#0c0c0c; padding:2px 0 5px; text-shadow:none; line-height:0 }
#bs .clock b svg { width:17px; height:28px; margin:0 3px; transform:skewX(-6deg) }
#bs .load { inset:0; display:flex; align-items:center; justify-content:center; text-align:center; white-space:pre-line; padding:20px; box-sizing:border-box; background:#000b; font-size:24px; font-weight:800; line-height:1.5; opacity:0; pointer-events:none; transition:opacity .4s; z-index:10 } #bs .load.on { opacity:1 }
#bs .hp, #bs .info { display:none } #bs .row.m { bottom:3% } #bs-eff { width:var(--bs); margin:0 auto 6px; text-align:center; font-size:12px; line-height:1.4; background:#000c; color:#fff; border-radius:10px; padding:6px 8px; box-sizing:border-box } #bs-eff:empty { display:none }
#bs .clock { left:4%; top:68.5%; width:31%; padding:3px 0 2px; border-radius:9px; background:radial-gradient(#22231c,#0b0b09); border:3px solid #4d4a40; box-shadow:0 6px 8px #000a, inset 0 0 8px #000; transform:none; line-height:1 }
#bs .clock::after { left:20%; width:60%; top:calc(100% + 3px); height:4px }
#bs .clock small { background:none; padding:0; font-size:8px; letter-spacing:1px; color:#b7c99a } #bs .clock b { background:none; padding:1px 0; font-size:0; line-height:0 } #bs .clock b svg { width:13px; height:22px; margin:0 2px }
#bs .clock span { display:block; font-size:11px; height:13px; letter-spacing:1px; text-shadow:0 0 5px #fc3 }
#bs .clock { left:3.5%; top:68%; width:31%; height:auto; aspect-ratio:235/164; padding:0; border:0; border-radius:0; background:center/100% 100% no-repeat; box-shadow:none; filter:drop-shadow(0 7px 5px #000b) }
#bs .clock::after { display:none } #bs .clock>* { position:absolute; left:0; right:0; margin:0; text-align:center; line-height:1 }
#bs .clock .lo { top:12%; height:auto; font-size:calc(var(--bs)*.029) } #bs .clock small { top:28%; font-size:calc(var(--bs)*.023); color:#a9bd8c } #bs .clock b { top:39% } #bs .clock .lm { top:68%; height:auto; font-size:calc(var(--bs)*.029) }
#bs .clock b svg { width:calc(var(--bs)*.035); height:calc(var(--bs)*.056); margin:0 1px; filter:drop-shadow(0 0 4px #7dff7a99) }
body.bs #actions { position:fixed; left:10px; right:10px; bottom:calc(env(safe-area-inset-bottom,0px) + 4px); margin:0; z-index:20 } body.bs #actions .btn { padding:8px 4px; font-size:13px; margin:0 !important }
#bs-msg { min-height:18px; margin:3px auto; font-size:12px } #bs-eff { max-height:44px; overflow:auto; font-size:11px; line-height:1.3; padding:3px 8px }
#bs .stage { overflow:hidden; -webkit-mask-image:linear-gradient(#000 88%,transparent) } #bs .stage .room { left:0; top:0; width:100%; height:100%; -webkit-mask-image:none }
#bs .stage .fig { pointer-events:none; -webkit-mask-image:radial-gradient(ellipse 21% 36% at 50% 72%,#000 62%,transparent); mask-image:radial-gradient(ellipse 21% 36% at 50% 72%,#000 62%,transparent) }
#bs .body { inset:0; transform-origin:50% 95%; animation:breath 3.8s ease-in-out infinite; transition:scale .6s; pointer-events:none } #bs .body.turn { scale:1.04 } #bs .body.lean { scale:1.11 } @keyframes breath { 50% { transform:translateY(-3px) scale(1.014) } }
#bs .lid { top:56.3%; width:3.6%; height:2.6%; border-radius:50%; background:#0b0806; transform:scaleY(0); animation:blink 5s infinite } @keyframes blink { 0%,93%,100% { transform:scaleY(0) } 96% { transform:scaleY(1.3) } }
#bs .cuff { right:24%; width:15%; z-index:2; filter:drop-shadow(0 6px 4px #000b); transition:.6s cubic-bezier(.3,1.4,.5,1); opacity:0; scale:2 } #bs .cuff.on { opacity:1; scale:1 } #bs .cuff.opp { top:50% } #bs .cuff.me { top:70% }
#bs .piece { z-index:2; right:6%; top:69%; width:13%; aspect-ratio:137/184; background:right center/auto 100% no-repeat; rotate:14deg; opacity:0; translate:0 -60px; transition:.6s cubic-bezier(.4,0,.6,1.7); filter:brightness(1.3) drop-shadow(0 6px 4px #000b) } #bs .piece.on { opacity:1; translate:0 0 }
#bs .smoke { left:100%; top:18%; width:60px; height:60px; translate:-30% -50%; border-radius:50%; background:radial-gradient(#ccc9,transparent 70%); opacity:0; pointer-events:none } #bs .sawed .smoke { left:83% } #bs .bang .smoke { animation:smoke 1.3s ease-out } @keyframes smoke { 15% { opacity:.9 } 100% { opacity:0; scale:2.8; translate:-10% -120% } }
#bs.shake { animation:shake2 .45s } @keyframes shake2 { 20%,60% { translate:-7px 3px } 40%,80% { translate:7px -3px } }
#bs .row img.new { animation:deal .55s both cubic-bezier(.3,1.4,.5,1) } @keyframes deal { from { transform:translateY(-90px) scale(1.7) rotate(25deg); opacity:0 } }
#bs .clock .lo, #bs .clock .lm { display:flex; justify-content:center; gap:3px; white-space:nowrap } #bs .clock .lo svg, #bs .clock .lm svg { width:calc(var(--bs)*.024); height:calc(var(--bs)*.035); flex:none }
#bs .stage .fig, #bs .stage .tint { -webkit-mask-image:none; mask-image:none }
#bs .lid { top:56.1%; width:4.2%; height:3.2%; overflow:hidden; border-radius:50%; background:none; transform:none; animation:none } #bs .lid::before, #bs .lid::after { content:""; position:absolute; left:-5%; width:110%; height:52%; background:#0c0906; top:-53% } #bs .lid::after { top:auto; bottom:-53% }
#bs .lid::before { animation:lidT 6.3s infinite } #bs .lid::after { animation:lidB 6.3s infinite } @keyframes lidT { 0%,40%,43%,88%,91%,93.5%,100% { top:-53% } 41.3%,89.3%,92.2% { top:0 } } @keyframes lidB { 0%,40%,43%,88%,91%,93.5%,100% { bottom:-53% } 41.3%,89.3%,92.2% { bottom:0 } }
#bs .hand { width:17%; z-index:5; translate:-50% -100%; transition:left .55s cubic-bezier(.4,0,.2,1), top .55s cubic-bezier(.4,0,.2,1), opacity .25s; opacity:0; pointer-events:none; filter:drop-shadow(0 10px 7px #000c) } #bs .hand.r { scale:-1 1 }
#bs .dim { inset:0 0 56% 0; background:#000; opacity:0; pointer-events:none; transition:opacity .6s } #bs.hurt1 .lamp { animation-duration:2s } #bs.hurt2 .lamp { animation-duration:.8s }
#bs.last::after { content:""; position:absolute; inset:0; pointer-events:none; box-shadow:inset 0 0 60px #c0101088; animation:heart 1.1s infinite } @keyframes heart { 50% { opacity:.25 } }
#bs .load { flex-direction:column; gap:14px } #bs .load .sh { display:flex; gap:7px; justify-content:center; flex-wrap:wrap } #bs .load i { display:block; width:18px; height:46px; border-radius:4px; border-bottom:13px solid #c9a23f; background:linear-gradient(90deg,#fff,#bbb); animation:inGun .6s ease-in forwards } #bs .load i.k { background:linear-gradient(90deg,#666,#111); outline:1px solid #777 } @keyframes inGun { to { transform:translateY(90px) scale(.4); opacity:0 } }
#bs .clock small.fin { color:#ff5a4a }
#bs .aim { left:6%; right:6%; top:73%; display:none; gap:8px; z-index:7 } #bs .aim.on { display:flex } #bs .aim button { flex:1; font:inherit; font-weight:700; padding:13px 4px; border-radius:12px; border:1px solid #c99a4a; background:#1c130dee; color:#f6e3c0 }`;
const DESC = { glass: "показала патрон в стволе", beer: "выбрасывает патрон из ствола", cigs: "+1 заряд жизни", cuffs: "соперник пропускает следующий ход", saw: "следующий выстрел наносит двойной урон", phone: "подсказал один из следующих патронов", inverter: "боевой и холостой меняются местами", adren: "крадёт предмет соперника", pills: "риск: +2 или −1 жизнь" };
let had = { true: [], false: [] };
let eff = [], box, gid, seen, secretN, until = 0, timers = [], steal = false, busy = false, ac, buf = {};
const q = (s) => (s === ".msg" ? $("bs-msg") : s === ".eff" ? $("bs-eff") : box.querySelector(s));
// цифры как на электронных часах: семь сегментов a-g
const SEG = ["abcdef", "bc", "abged", "abgcd", "fgbc", "afgcd", "afgedc", "abc", "abcdefg", "abcdfg"];
const RECT = { a: "3,0,10,3", b: "13,2,3,11", c: "13,15,3,11", d: "3,25,10,3", e: "0,15,3,11", f: "0,2,3,11", g: "3,12.5,10,3" };
const digit = (n) => `<svg viewBox="0 0 16 28">${Object.entries(RECT).map(([k, r]) => { const [x, y, w, h] = r.split(","); return `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="1" fill="${SEG[n].includes(k) ? "#8dff86" : "#14241555"}"/>`; }).join("")}</svg>`;
// рука соперника: появляется, только когда он что-то берёт
const HAND = `<svg viewBox="0 0 100 150"><path d="M30 0h40l6 70-8 6H32l-8-6z" fill="#1b1610"/><path d="M26 66h48l4 34c2 14-4 20-6 34-2 12-12 12-11 0l1-18-6 2-1 24c-1 12-13 12-13 0V118l-5-1-2 22c-2 12-13 9-12-2l2-26-6-6-6 14c-6 9-14 3-9-7l13-28z" fill="#2a2119" stroke="#4a3b2a" stroke-width="2"/></svg>`;
function reach(x, y, right) {
  const h = el("div", "hand" + (right ? " r" : "")); h.innerHTML = HAND; h.style.left = x + "%"; h.style.top = "40%"; box.appendChild(h);
  void h.offsetWidth; h.style.opacity = 1; h.style.top = y + "%";
  later(() => { h.style.top = "40%"; h.style.opacity = 0; }, 800); later(() => h.remove(), 1500);
}
function loading(text, r) { const o = q(".load"); o.textContent = text; o.classList.add("on");
  if (r) { const sh = el("div", "sh"); [...Array(r.live).fill(""), ...Array(r.blank).fill("k")].forEach((c, i) => { const s = el("i", c); s.style.animationDelay = 1.8 + i * .14 + "s"; sh.appendChild(s); }); o.appendChild(sh); play("reload"); } later(() => o.classList.remove("on"), 3200); }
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
  box.innerHTML = `<div class="stage"><img class="room" src="${BSA.plate}"><div class="body"><img class="room fig" src="${BSA.fig}"><img class="room tint" src="${BSA.fig}"><div class="lid" style="left:44.9%"></div><div class="lid" style="left:51.1%"></div></div></div><img class="cuff" src="${BSA.cuffs}"><div class="piece" style="background-image:url(${BSA.gun})"></div><div class="foe"><div class="b"></div><div class="h"></div></div><div class="table"></div><div class="felt" style="background-image:url(${BSA.felt})"></div><div class="lamp"></div><div class="dim"></div><div class="row o"></div>
<div class="gun"><img src="${BSA.gun}"><div class="flash"></div><div class="smoke"></div></div><div class="row m"></div><div class="hp o"></div><div class="hp m"></div><div class="info"></div><div class="clock" style="background-image:url(${BSA.clock})"><span class="lo"></span><small>ПАТРОНОВ</small><b></b><span class="lm"></span></div><div class="msg"></div>
<div class="aim"><button data-t="enemy">🎯 В соперника</button><button data-t="self">💀 В себя</button></div><div class="note"></div><div class="card"></div><div class="red"></div><div class="dark"></div><div class="load"></div>`;
  $("bwrap").before(box);
  new ResizeObserver(fit).observe(box);      // размер известен только когда экран показан
  const m = el("div"); m.id = "bs-msg"; box.after(m); const f = el("div"); f.id = "bs-eff"; m.after(f);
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
      if (!had[mine].includes(k)) { i.className = "new"; i.style.animationDelay = list.indexOf(k) * .18 + "s"; }
      const my = G.status === "active" && G.turn === G.you;
      i.onclick = () => {
        if (!mine) { if (steal && k !== "adren") card(k, () => { steal = false; act({ t: "use", item: "adren", steal: k }); }, "Украсть и использовать"); else card(k); return; }
        card(k, my && (() => { if (k === "adren") { steal = true; q(".msg").textContent = "Выберите предмет соперника"; items(e); } else act({ t: "use", item: k }); }));
      };
      row.appendChild(i);
    });
    had[mine] = list.slice();
  });
}
function help() {
  const c = q(".card"); c.innerHTML = "<p><span><b>⚡ Молнии</b>: вверху здоровье соперника, внизу ваше</span></p>" + Object.keys(NAMES).map((k) => `<p><img src="${BSA[k]}"><span><b>${NAMES[k]}</b> — ${DESC[k]}</span></p>`).join("") + `<p><i></i><span><b>Боевой патрон</b> — белый: наносит урон</span></p><p><i class="k"></i><span><b>Холостой патрон</b> — чёрный: урона нет</span></p>`;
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
  const wait = Math.max(0, queue - Date.now()), len = (x.t === "use" ? (x.item === "pills" || x.stolen === "pills" ? 3200 : 2200) : 4000) + (x.reload || x.round_won ? 2600 : 0);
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
    if (!mine) { q(".body").classList.add("lean"); later(() => q(".body").classList.remove("lean"), 1500); }
    if (!mine) { const i = [...q(".row.o").children].find((n) => n.alt === NAMES[x.item]); reach(i ? (i.offsetLeft + q(".row.o").offsetLeft + i.offsetWidth / 2) / box.clientWidth * 100 : 50, 49); }
    if (x.stolen) { fly("adren", mine); later(() => fly(k, mine, mine ? "41%" : "86%"), 500); } else fly(k, mine);
    q(".msg").textContent = `${who}: ${x.stolen ? "адреналин → " : ""}${NAMES[k]}` + (k === "beer" ? ` · выброшен ${shellName}` : "") + (x.heal ? ` · ${x.heal > 0 ? "+2" : "−1"} HP` : "") + (k === "inverter" ? " · патрон перевёрнут" : "");
    if (k === "beer") later(() => rack(x.shell), 600);
    if (k === "cuffs" || k === "saw") later(() => play("click", 1.5), 600);
    if (x.heal < 0) later(() => anim(mine ? ".red" : ".tint", mine ? "go" : "hurt"), 1100);
  } else {
    const atMe = mine === (x.target === "self"), gun = q(".gun");
    gun.classList.add(atMe ? "self" : "enemy"); gun.classList.toggle("sawed", !!x.sawed); if (!mine) { anim(".body", "lean"); reach(32, 60); reach(68, 60, true); }
    q(".msg").textContent = who + (x.target === "self" ? " — в себя…" : mine ? " — в соперника…" : " — в вас…");
    later(() => {
      if (x.dmg) { play("shot"); box.classList.remove("shake"); void box.offsetWidth; box.classList.add("shake"); anim(".gun", "bang"); anim(".gun", "kick"); if (atMe) anim(".red", "go"); else anim(".tint", "hurt"); haptic("err"); }
      else play("click", 1.5);
      q(".msg").textContent = (x.dmg ? `💥 Боевой! −${x.dmg}` : "Щёлк… холостой") + (x.skipped ? (mine ? " · соперник в наручниках" : " · вы в наручниках") : "");
    }, 900);
    later(() => { gun.classList.remove("self", "enemy", "kick", "bang", "sawed"); q(".body").classList.remove("lean"); rack(x.shell); }, 2000);
  }
  if (x.round_won || x.reload) later(() => {
    loading((x.round_won ? (x.round_won === (G.you === "w" ? 1 : -1) ? "Раунд ваш! " : "Раунд за соперником. ") : "") + (x.reload ? `Заряжаю: боевых ${x.reload.live}, холостых ${x.reload.blank}` : ""), x.reload);
  }, 2100);
}
// сцена повторяет кадрирование картинки, чтобы глаза и фигура совпадали на любом экране
function fit() {
  if (!box || !box.clientWidth) return;
  const k = Math.max(box.clientWidth / 672, box.clientHeight * .44 / 556), st = q(".stage").style;
  st.width = 672 * k + "px"; st.height = 556 * k + "px"; st.left = (box.clientWidth - 672 * k) / 2 + "px"; st.top = (box.clientHeight * .44 - 556 * k) * .4 + "px";
}
function sync() {
  if (!G || G.kind !== "buck") return close();
  if (!box) build();
  document.body.classList.add("bs");
  if (!$("bs-help")) { const b = el("button", "", "❓"); b.id = "bs-help"; b.style.cssText = "border:0;border-radius:14px;background:var(--card);font-size:16px;padding:5px 12px"; b.onclick = help; $("emo-btn").after(b); }
  if (gid !== G.id) { gid = G.id; seen = secretN = null; until = 0; timers.forEach(clearTimeout); timers = []; steal = false; had = { true: [], false: [] }; eff = []; queue = 0; q(".eff").textContent = ""; q(".msg").textContent = ""; }
  const e = G.eng; if (!e || G.status === "waiting") return;
  const mine = G.you === "w" ? 1 : -1, x = e.last, n = x ? x.n : 0;
  if (seen !== null && n > seen) enqueue(x, x.by === mine);
  else if (seen === null) { loading(`Заряжаю дробовик\nбоевых: ${e.loaded.live}\nхолостых: ${e.loaded.blank}`, e.loaded); q(".msg").textContent = `Раунд ${e.round}, счёт ${e.wins.me}:${e.wins.opp}. Нажмите на дробовик, чтобы выстрелить.`; }
  seen = n;
  if (e.secret && e.secret.n !== secretN) { if (secretN !== null) later(() => { note(e.secret.text); if (e.secret.text.startsWith("Патрон в стволе")) { pic(e.secret.text.includes("боевой") ? "gunlive" : "gunblank"); later(() => pic("gun"), 4500); } }, 1400); secretN = e.secret.n; } else if (secretN === null) secretN = 0;
  items(e);
  const bolts = (v) => Array.from({ length: e.max }, (_, i) => `<svg viewBox="0 0 10 16"><path d="M6 0L0 9h4L3 16l7-10H6z" fill="${i < v ? "#ffc933" : "#4a4636"}"/></svg>`).join("");
  q(".clock .lo").innerHTML = bolts(e.hp.opp); q(".clock .lm").innerHTML = bolts(e.hp.me);
  const cuff = q(".cuff"); cuff.className = "cuff" + (e.cuffed ? " on " + e.cuffed : ""); q(".piece").classList.toggle("on", e.saw);
  fit();
  const lost = e.max - e.hp.me + (e.max - e.hp.opp);
  q(".dim").style.opacity = Math.min(.5, lost * .09); box.classList.toggle("hurt1", lost > 1); box.classList.toggle("hurt2", lost > 3); box.classList.toggle("last", e.hp.me === 1);
  q(".clock small").textContent = e.final ? "ФИНАЛ" : "ПАТРОНОВ"; q(".clock small").classList.toggle("fin", !!e.final);
  q(".body").classList.toggle("turn", G.status === "active" && G.turn !== G.you);
  q(".clock b").innerHTML = [...String(e.left).padStart(2, "0")].map((d) => digit(+d)).join("");
  const hp = (v) => "⚡".repeat(Math.max(0, v)) + "▫".repeat(e.max - Math.max(0, v));
  q(".hp.o").textContent = `${(G.you === "w" ? G.black : G.white) || "…"}  ${hp(e.hp.opp)}${e.cuffed === "opp" ? "  ⛓" : ""}`;
  q(".hp.m").textContent = `Вы ${hp(e.hp.me)}${e.cuffed === "me" ? "  ⛓" : ""}`;
  q(".info").textContent = `Раунд ${e.round} · счёт ${e.wins.me}:${e.wins.opp} · патронов ${e.left}${e.saw ? " · ствол спилен, урон ×2" : ""}`;
  q(".foe").classList.toggle("on", G.status === "active" && G.turn !== G.you);
  if (!q(".gun").classList.contains("enemy") && !q(".gun").classList.contains("self")) q(".gun").classList.toggle("sawed", e.saw);
}
function close() { timers.forEach(clearTimeout); timers = []; if ($("bs-help")) $("bs-help").remove(); if ($("bs-msg")) { $("bs-msg").remove(); $("bs-eff").remove(); } if (box) box.remove(); box = null; gid = null; document.body.classList.remove("bs"); }
window.BS = { sync, close };
})();
