// Русская рулетка: графический экран. Правила и ходы - на сервере, здесь только показ, анимации и звук.
(() => {
const CSS = `
body.rou #bwrap, body.rou .player { display:none }
#rou { width:var(--bs); margin:0 auto; border-radius:18px; padding:12px; box-sizing:border-box; color:#eee; position:relative; overflow:hidden;
  background:radial-gradient(ellipse at 50% 45%, #5a3d22 0, #24170e 48%, #080605 100%); box-shadow:0 8px 30px #0009 }
#rou .p { display:flex; justify-content:space-between; align-items:center; padding:6px 10px; border-radius:12px; font-weight:700; transition:.3s }
#rou .p.on { background:#ffcf6b22; box-shadow:0 0 18px #ffcf6b55 }
#rou .hp i { display:inline-block; width:9px; height:22px; margin-left:4px; border-radius:5px 5px 2px 2px; background:linear-gradient(#ffd27a,#b5771f); transition:.5s }
#rou .hp i.off { background:#333; transform:scale(.7) }
#rou .gun { display:block; width:100%; transition:transform .45s cubic-bezier(.3,1.4,.5,1) }
#rou .gun.up { transform:rotate(-90deg) scale(.72) } #rou .gun.down { transform:rotate(90deg) scale(.72) }
#rou .gun.kick { animation:kick .35s } #rou .cyl { transform-origin:128px 62px; transition:transform .9s cubic-bezier(.2,.8,.2,1) }
#rou .info, #rou .msg { text-align:center; margin:4px 0; font-size:14px } #rou .msg { min-height:42px; font-weight:700; font-size:16px }
#rou .b { display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-top:8px }
#rou button { font:inherit; font-weight:700; color:#f6e3c0; background:linear-gradient(#4a3a2a,#231a12); border:1px solid #b5893f; border-radius:12px; padding:14px 6px }
#rou button:disabled { opacity:.35 } #rou button:active { transform:scale(.96) }
#rou .mute { position:absolute; right:8px; top:50%; padding:6px 9px; z-index:2 }
#rou .flash { position:absolute; inset:0; background:#fff3c4; opacity:0; pointer-events:none }
#rou.bang { animation:shake .45s } #rou.bang .flash { animation:flash .45s }
@keyframes kick { 40% { translate:-14px 0; rotate:-14deg } }
@keyframes shake { 20%,60% { translate:-7px 3px } 40%,80% { translate:7px -3px } }
@keyframes flash { 10% { opacity:.95 } }`;
const GUN = `<svg class="gun" viewBox="0 0 300 180">
<path d="M62 70 L98 68 L104 100 C98 128 88 150 80 172 L36 164 C40 130 50 108 62 70Z" fill="#5b3419" stroke="#2b170a" stroke-width="3"/>
<path d="M60 42 H176 V84 H96 L62 76Z" fill="#6d7178" stroke="#23252a" stroke-width="3"/>
<rect x="174" y="44" width="104" height="22" rx="4" fill="#8a8f97" stroke="#23252a" stroke-width="3"/>
<rect x="174" y="66" width="74" height="11" rx="5" fill="#575b62"/><path d="M268 44 l6-9 h6 v9" fill="#555"/>
<path d="M62 44 L48 26 L62 24 L76 42Z" fill="#54575d"/><path d="M106 84 C100 118 150 118 150 84" fill="none" stroke="#53565c" stroke-width="6"/>
<path d="M126 86 q-4 14 6 22" fill="none" stroke="#c7a15a" stroke-width="5"/>
<g class="cyl"><circle cx="128" cy="62" r="29" fill="#9aa0a8" stroke="#23252a" stroke-width="3"/>
${[0,1,2,3,4,5].map(i => `<circle cx="${128 + 17 * Math.cos(i * 1.047)}" cy="${62 + 17 * Math.sin(i * 1.047)}" r="6.5" fill="#1b1c20"/>`).join("")}
<circle cx="128" cy="62" r="4" fill="#333"/></g></svg>`;
let box = null, seen = null, gid = null, spin = 0, ac = null, hum = null, beat = 0, busy = false;
const muted = () => { try { return localStorage.getItem("rouMute") === "1"; } catch (e) { return false; } };

function tone(freq, dur, vol, type = "sine", delay = 0) {
  if (muted() || !ac) return;
  const o = ac.createOscillator(), g = ac.createGain(), t = ac.currentTime + delay;
  o.type = type; o.frequency.setValueAtTime(freq, t);
  g.gain.setValueAtTime(vol, t); g.gain.exponentialRampToValueAtTime(.001, t + dur);
  o.connect(g).connect(ac.destination); o.start(t); o.stop(t + dur);
}
function bang() {
  if (muted() || !ac) return;
  const n = ac.sampleRate * .6, b = ac.createBuffer(1, n, ac.sampleRate), d = b.getChannelData(0);
  for (let i = 0; i < n; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / n, 4);
  const s = ac.createBufferSource(); s.buffer = b; s.connect(ac.destination); s.start(); tone(70, .5, .6);
}
function ambience(on) {
  if (hum) { hum.stop(); hum = null; }
  clearInterval(beat); beat = 0;
  if (!on || muted() || !ac) return;
  hum = ac.createOscillator(); const g = ac.createGain(); g.gain.value = .05; hum.frequency.value = 55; hum.type = "triangle";
  hum.connect(g).connect(ac.destination); hum.start();
  beat = setInterval(() => { if (G && G.eng && G.status === "active" && G.eng.hp.me === 1) { tone(60, .14, .35); tone(55, .14, .25, "sine", .22); } }, 1100);
}
function audio() {
  try { if (!ac) ac = new (window.AudioContext || window.webkitAudioContext)(); if (ac.state === "suspended") ac.resume(); if (!hum) ambience(true); } catch (e) {}
}
async function shoot(target) {
  if (busy) return;
  busy = true; audio(); tone(900, .05, .2, "square"); sync();
  try { applyGame((await api("/api/chess/act", { id: G.id, a: { t: "shoot", target } })).game); }
  catch (e) { toast(e.message); }
  busy = false; if (G && G.kind === "rou") sync();
}
function build() {
  if (!$("rou-css")) { const s = el("style"); s.id = "rou-css"; s.textContent = CSS; document.head.appendChild(s); }
  box = el("div"); box.id = "rou";
  box.innerHTML = `<div class="p op"><span></span><span class="hp"></span></div><div class="msg"></div>${GUN}<div class="info"></div>
<div class="p me"><span></span><span class="hp"></span></div><div class="b"><button data-t="enemy">🎯 В соперника</button><button data-t="self">💀 В себя</button></div>
<button class="mute"></button><div class="flash"></div>`;
  $("bwrap").before(box);
  box.querySelectorAll("[data-t]").forEach((b) => { b.onclick = () => shoot(b.dataset.t); });
  box.querySelector(".mute").onclick = () => { try { localStorage.setItem("rouMute", muted() ? "0" : "1"); } catch (e) {} audio(); ambience(true); sync(); };
  box.addEventListener("pointerdown", audio);
}
function turnGun() {
  box.querySelector(".gun").classList.remove("up", "down", "kick");
  box.querySelector(".cyl").style.transform = `rotate(${spin}deg)`;
}
function event(x, mine) {
  const gun = box.querySelector(".gun"), live = x.shell === "L", atMe = mine === (x.target === "self");
  const msg = box.querySelector(".msg");
  gun.classList.add(atMe ? "down" : "up"); msg.textContent = (mine ? "Вы стреляете " : "Соперник стреляет ") + (x.target === "self" ? "в себя…" : mine ? "в соперника…" : "в вас…");
  tone(500, .06, .25, "square", .1); tone(350, .08, .25, "square", .45);
  setTimeout(() => {
    if (!box) return;
    if (live) { bang(); box.classList.remove("bang"); void box.offsetWidth; box.classList.add("bang"); gun.classList.add("kick"); try { tg.HapticFeedback.notificationOccurred("error"); } catch (e) {} }
    else tone(1400, .04, .3, "square");
    msg.textContent = (live ? "💥 Боевой! −1 HP " + (atMe ? "у вас" : "у соперника") : "💨 Щёлк… холостой") + (x.extra ? (mine ? " · вы ходите ещё раз" : " · соперник ходит ещё раз") : "");
  }, 800);
  setTimeout(() => {
    if (!box) return;
    if (x.reload) { spin += 720; msg.textContent = `🔄 Новый барабан: боевых ${x.reload.live}, холостых ${x.reload.blank}`; [0, 1, 2, 3].forEach((i) => tone(700, .05, .2, "square", i * .18)); }
    turnGun();
  }, 2000);
}
function sync() {
  if (!G || G.kind !== "rou") return close();
  if (!box) build();
  document.body.classList.add("rou");
  if (gid !== G.id) { gid = G.id; seen = null; box.querySelector(".msg").textContent = ""; turnGun(); }
  const e = G.eng, mineSide = G.you === "w" ? 1 : -1;
  const names = [G.you === "w" ? G.black : G.white, "Вы"];
  [".op", ".me"].forEach((sel, i) => {
    const row = box.querySelector(sel), hp = e ? (i ? e.hp.me : e.hp.opp) : 4;
    row.firstChild.textContent = names[i] || "ждём друга…";
    row.lastChild.innerHTML = [0, 1, 2, 3].map((k) => `<i class="${k < hp ? "" : "off"}"></i>`).join("");
    row.classList.toggle("on", G.status === "active" && (G.turn === G.you) === !!i);
  });
  box.querySelector(".info").textContent = e ? `В барабане: боевых ${e.live} · холостых ${e.blank}` : "";
  box.querySelector(".mute").textContent = muted() ? "🔇" : "🔊";
  box.querySelectorAll("[data-t]").forEach((b) => { b.disabled = busy || G.status !== "active" || G.turn !== G.you; });
  const last = e && e.last, n = last ? last.n : 0;
  if (seen !== null && n > seen) event(last, last.by === mineSide);
  else if (seen === null && G.status === "active") box.querySelector(".msg").textContent = "Барабан заряжен. Порядок патронов неизвестен.";
  seen = n;
}
function close() { ambience(false); if (box) box.remove(); box = null; gid = null; document.body.classList.remove("rou"); }
window.Roulette = { sync, close, muted };
})();
