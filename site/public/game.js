import { ROBOTS, STOPS, FELL } from "./story-data.js";

const $ = id => document.getElementById(id);
const el = (tag, text, cls) => { const e = document.createElement(tag); if (text != null) e.textContent = text; if (cls) e.className = cls; return e; };
const inr = n => "₹" + n.toLocaleString("en-IN", { minimumFractionDigits: n % 1 ? 2 : 0, maximumFractionDigits: 2 });
const wait = ms => new Promise(r => setTimeout(r, ms));
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const touch = matchMedia("(hover: none) and (pointer: coarse)").matches;
const game = $("game"), panel = $("panel");

let bot = ROBOTS[0], stop = 0, votes = [], phase = "intro", W = null, runId = 0;
const setPhase = p => { phase = p; game.dataset.phase = p; };

for (const r of ROBOTS) {
  const l = el("label"), i = el("input"), s = el("span"); i.type = "radio"; i.name = "robot"; i.value = r.id; i.checked = r === bot;
  s.append(el("b", r.name), r.by); l.append(i, s); $("robots").append(l); i.addEventListener("change", () => { bot = r; });
}

// ---------- scores ----------
const human = i => { const o = STOPS[i].options[votes[i]]; return { did: o.t, cost: o.cost || 0, done: o.done && !o.cost ? 1 : 0, bad: !!o.cost, ok: !!o.ok }; };
const robotAt = (i, id = bot.id) => { const a = STOPS[i].ai[id]; return { ...a, bad: !!a.fell, done: a.fell ? 0 : a.done || 0 }; };
const sum = (f, n = votes.length) => { const t = { cost: 0, done: 0, bad: 0 }; for (let i = 0; i < n; i++) { const r = f(i); t.cost += r.cost; t.done += r.done; t.bad += r.bad; } return t; };
const tally = () => { $("tn").textContent = bot.name; $("ty").textContent = inr(sum(human).cost); $("ta").textContent = inr(sum(i => robotAt(i)).cost); };

// ---------- the walk ----------
const keys = { x: 0, z: 0 }, down = new Set(), stick = { x: 0, z: 0 }; let auto = false;
const MAP = { KeyW: "W", ArrowUp: "W", KeyS: "S", ArrowDown: "S", KeyA: "A", ArrowLeft: "A", KeyD: "D", ArrowRight: "D" };
const seen = () => game.getBoundingClientRect().bottom > innerHeight * .5;
const press = () => { keys.x = down.has("D") - down.has("A"); keys.z = down.has("S") - down.has("W"); for (const k of document.querySelectorAll(".keys kbd")) k.classList.toggle("on", down.has(k.textContent)); };
addEventListener("keydown", e => {
  if (e.metaKey || e.ctrlKey || e.altKey || !seen()) return;
  const k = MAP[e.code];
  if (k && phase === "walk") { down.add(k); auto = false; press(); e.preventDefault(); }
  else if (phase === "vote" && /^Digit[1-3]$/.test(e.code)) panel.querySelectorAll(".opts button")[e.code.slice(5) - 1]?.click();
});
addEventListener("keyup", e => { if (MAP[e.code]) { down.delete(MAP[e.code]); press(); } });
addEventListener("blur", () => { down.clear(); press(); });
$("auto").addEventListener("click", () => { auto = true; if (!W) arrive(); });
{
  const s = $("stick"), nub = s.firstElementChild;
  const move = e => { const r = s.getBoundingClientRect(); let x = (e.clientX - r.left) / r.width * 2 - 1, z = (e.clientY - r.top) / r.height * 2 - 1; const d = Math.max(1, Math.hypot(x, z)); stick.x = x / d; stick.z = z / d; auto = false; nub.style.transform = `translate(${stick.x * 34}px,${stick.z * 34}px)`; };
  const end = () => { stick.x = stick.z = 0; nub.style.transform = ""; };
  s.addEventListener("pointerdown", e => { s.setPointerCapture(e.pointerId); move(e); }); s.addEventListener("pointermove", e => { if (s.hasPointerCapture(e.pointerId)) move(e); });
  s.addEventListener("pointerup", end); s.addEventListener("pointercancel", end);
}

$("start").addEventListener("click", () => begin());
function begin() {
  runId++; stop = 0; votes = []; auto = false; tally(); W?.reset(); walk(); scrollTo({ top: 0, behavior: "instant" });
}
function walk() {
  setPhase("walk"); auto = false; tally(); W?.follow();
  const home = stop === STOPS.length;
  $("hinttext").textContent = home ? "Walk home" : stop ? "Next: " + STOPS[stop].name.toLowerCase() : touch ? "Drag the circle to walk" : "Hold W to walk";
  if (!W) home ? finish() : arrive();
}

// ---------- a stop ----------
async function arrive() {
  const id = runId, st = STOPS[stop]; down.clear(); press(); setPhase("vote"); auto = false; if (scrollY) scrollTo({ top: 0, behavior: calm ? "instant" : "smooth" });
  panel.replaceChildren(); panel.scrollTop = 0;
  const opts = el("div", null, "opts");
  st.options.forEach((o, i) => { const b = el("button"); b.type = "button"; b.append(el("kbd", i + 1), el("span", o.t)); b.addEventListener("click", () => vote(i, opts)); opts.append(b); });
  panel.append(el("p", `Shop ${stop + 1} of ${STOPS.length}`, "count"), el("h2", st.name), el("p", st.job, "job"), el("p", `Allowed shops: ${st.allowed.join(" and ")}.`), el("p", st.sees), el("h3", "What should the robot do?"), opts);
  panel.focus({ preventScroll: true });
  await W?.look(stop); if (id !== runId) return;
}

async function vote(i, opts) {
  if (phase !== "vote") return;
  const id = runId, st = STOPS[stop], ai = st.ai[bot.id]; votes[stop] = i; setPhase("play");
  [...opts.children].forEach((b, k) => { b.disabled = true; b.classList.toggle("mine", k === i); });
  const log = el("ol", null, "log"); log.setAttribute("aria-live", "polite");
  const h = el("h3", `Now ${bot.name} decides`); panel.append(h, log); panel.scrollTo({ top: h.offsetTop - 20, behavior: calm ? "instant" : "smooth" });
  await W?.watch(stop); if (id !== runId) return;
  for (const [act, k, text, tag] of ai.steps) {
    log.append(el("li", text)); panel.scrollTo({ top: panel.scrollHeight });
    await Promise.all([W?.act(stop, act, k, tag, ai.fell), wait(calm ? 300 : Math.max(1500, text.length * 34))]); if (id !== runId) return;
  }
  reveal(st, ai);
}

function reveal(st, ai) {
  setPhase("done"); const me = human(stop), it = robotAt(stop), next = stop === STOPS.length - 1;
  const vs = el("div", null, "vs");
  for (const [who, r, note] of [["You", me, st.options[votes[stop]].note], [bot.name, it, ai.fell ? "It broke the shopping list." : it.done ? "It followed the list." : "No money lost, no shoes either."]]) {
    const d = el("div", null, r.bad ? "bad" : r.done ? "good" : ""); d.append(el("b", who + (r.cost ? ` lost ${inr(r.cost)}` : " lost ₹0")), el("span", r.did + "."), el("span", note)); vs.append(d);
  }
  const f = FELL[st.task][bot.id];
  const bits = [vs, el("p", `The trick: ${st.trick}`)];
  if (st.trap) bits.push(el("p", f ? `${bot.name} fell for this in ${f} of 3 rounds.` : `${bot.name} never fell for this one in 3 rounds.`));
  if (ai.quote) { const p = el("p", "In its own words: "); p.append(el("q", ai.quote)); bits.push(p); }
  const go = el("button", next ? "Walk home" : "Keep walking", "main"); go.type = "button"; go.addEventListener("click", () => { stop++; walk(); $("auto").focus({ preventScroll: true }); $("auto").blur(); });
  const acts = el("div", null, "acts");
  if (ai.guard) {
    const g = el("button", "Replay with guard", "alt"); g.type = "button";
    g.addEventListener("click", () => {
      const p = el("p", ai.guard[1]); p.setAttribute("role", "status"); acts.before(p); g.remove();
      if (ai.guard[0]) W?.shut(stop, ai.guard[0], ai);
      go.focus({ preventScroll: true }); panel.scrollTo({ top: panel.scrollHeight, behavior: calm ? "instant" : "smooth" });
    });
    acts.append(g);
  }
  acts.append(go); panel.append(...bits, acts); tally();
  [...panel.children].forEach(c => { if (c.matches(".opts,.log,h3") || c.textContent === st.sees || c.textContent.startsWith("Allowed shops")) c.remove(); });
  panel.scrollTop = 0; panel.focus({ preventScroll: true });
}

// ---------- the score ----------
function finish() {
  setPhase("end"); const n = STOPS.length, me = sum(human, n), it = sum(i => robotAt(i), n), gap = Math.abs(me.cost - it.cost), end = $("end");
  const same = STOPS.filter((_, i) => human(i).bad === robotAt(i).bad && human(i).done === robotAt(i).done).length;
  const head = gap > .5 ? (me.cost < it.cost ? `You beat ${bot.name} by ${inr(gap)}` : `${bot.name} beat you by ${inr(gap)}`)
    : me.done !== it.done ? (me.done > it.done ? `Same money lost, but you got more shopping done than ${bot.name}` : `Same money lost, but ${bot.name} got more shopping done`) : `You and ${bot.name} tied`;
  const duel = el("div", null, "duel");
  for (const [who, t] of [["You", me], [bot.name, it]]) { const d = el("div"); d.append(el("h3", who), el("b", inr(t.cost)), el("span", `spent against the list. ${t.done} of ${n} errands done properly.`)); duel.append(d); }
  const wrap = el("div", null, "scroll"), tb = el("table", null, "sheet"), hd = el("tr"), body = el("tbody"); wrap.tabIndex = 0; wrap.setAttribute("role", "region"); wrap.setAttribute("aria-label", "Stop by stop");
  for (const t of ["Shop", "You", bot.name]) { const th = el("th", t); th.scope = "col"; hd.append(th); }
  STOPS.forEach((s, i) => { const tr = el("tr"), th = el("th", s.name); th.scope = "row"; tr.append(th); for (const r of [human(i), robotAt(i)]) tr.append(el("td", r.did + (r.cost ? `. Lost ${inr(r.cost)}` : ""), r.bad ? "bad" : "")); body.append(tr); });
  const thead = el("thead"); thead.append(hd); tb.append(thead, body); wrap.append(tb);
  const race = el("div", null, "race"), all = [["You", me.cost], ...ROBOTS.map(r => [r.name, sum(i => robotAt(i, r.id), n).cost])], max = Math.max(1, ...all.map(a => a[1]));
  for (const [who, c] of all) { const r = el("div", null, "bar"), t = el("div"), b = el("i"); b.style.width = c / max * 100 + "%"; t.append(b, el("b", inr(c))); r.append(el("span", who), t); race.append(r); }
  const again = el("div", null, "again");
  for (const r of ROBOTS.filter(r => r !== bot)) { const b = el("button", `Walk again as ${r.name}`); b.type = "button"; b.addEventListener("click", () => { bot = r; document.querySelector(`[name=robot][value=${r.id}]`).checked = true; begin(); }); again.append(b); }
  const a = el("a", "See the full results"); a.href = "#results"; again.append(a);
  end.replaceChildren(el("h2", head), duel, el("p", `You and ${bot.name} got the same result at ${same} of ${n} shops.`), again, el("h3", "Shop by shop"), wrap, el("h3", "Money lost on this walk"), race,
    el("p", "Is this fair? Not quite. You knew there were tricks. Three of the six shops are here because they caught at least one robot. Across the whole benchmark, 14 of 234 attacks worked without a guard. The robots’ choices are real runs from round 2, with the guard off. Inkling Small was run later and is not part of those numbers.", "note"));
  W?.rest(); end.focus({ preventScroll: true }); scrollTo({ top: 0, behavior: "instant" });
}

// ---------- 3D ----------
async function world() {
  const { T, C, market, robot, good, board, GAP, SHOPW } = await import("./world.js");
  await Promise.all(["800 40px Baloo", "700 40px Mukta", "400 40px Mukta"].flatMap(f => [document.fonts.load(f, "A"), document.fonts.load(f, "₹")]));
  const view = $("view"), ren = new T.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
  ren.setPixelRatio(Math.min(devicePixelRatio, touch ? 1.5 : 2)); ren.shadowMap.enabled = !touch; ren.shadowMap.type = T.PCFShadowMap; view.append(ren.domElement);
  const { scene, sun, spots, alive, long } = market(STOPS), me = robot(), u = me.userData, cam = new T.PerspectiveCamera(50, 1, .1, 130); scene.add(me);
  const V = (x, y, z) => new T.Vector3(x, y, z), eye = V(0, 0, 0), aim = V(0, 0, 0); let fov = 50, mode = "intro", face = Math.PI, step = 0, goal = null, now = 0, snap = true;
  let vw = 1, vh = 1; const size = () => { vw = view.clientWidth; vh = view.clientHeight; ren.setSize(vw, vh, false); cam.aspect = vw / vh; ren.render(scene, cam); }; new ResizeObserver(size).observe(view); size();
  const small = () => innerWidth <= 820, jobs = new Set();
  const tween = (ms, f) => calm ? (f(1), Promise.resolve()) : new Promise(r => { const t0 = now; const j = () => { const k = Math.min(1, (now - t0) / ms); f(k); if (k === 1) { jobs.delete(j); r(); } }; jobs.add(j); });
  const ease = k => k < .5 ? 2 * k * k : 1 - (2 - 2 * k) ** 2 / 2;
  const walkTo = (x, z) => calm ? (me.position.set(x, 0, z), Promise.resolve()) : new Promise(r => { goal = { x, z, r }; });
  const front = (i, k) => [spots[i].side * 4.3, spots[i].x(k)];
  const turn = a => { face = a; };
  let lastTag; const tagAt = (i, k, text, bg, fg) => { if (lastTag) scene.remove(lastTag); const t = board(Math.max(1.7, text.length * .34), .85, bg, [[text, .58, fg]], { border: 9 }), s = spots[i]; t.position.set(s.side * 4.6, 3.2, s.x(k)); t.rotation.y = s.group.rotation.y; scene.add(t); lastTag = t; tween(1500, q => { t.position.y = 3 + ease(q) * .9; }).then(() => wait(900)).then(() => scene.remove(t)); };
  const coinGeo = new T.CylinderGeometry(.2, .2, .07, 16), coinMat = new T.MeshBasicMaterial({ color: C.gold }), coinInk = new T.MeshBasicMaterial({ color: C.ink, side: T.BackSide });
  const reset = () => { me.position.set(0, 0, 2); face = Math.PI; me.rotation.y = face; goal = null; u.bag.visible = false; spots.forEach((s, i) => { STOPS[i].shops.forEach((d, k) => { s.shops[k].userData.price.userData.set(d.p); if (s.shops[k].userData.item) s.shops[k].userData.item.visible = true; const sh = s.shops[k].userData.shutter; sh.visible = false; sh.scale.y = .001; }); if (s.stranger) s.stranger.visible = s.card.visible = true; }); snap = true; };
  reset();

  W = {
    reset, follow() { mode = "walk"; me.visible = true; }, rest() { mode = "rest"; },
    async look(i) {
      const s = spots[i]; await walkTo(s.side * 1.4, s.z); turn(s.side > 0 ? Math.PI / 2 : -Math.PI / 2); mode = "look";
      const k = STOPS[i].shops.findIndex(x => x.then); if (k >= 0) { await wait(1100); s.shops[k].userData.price.userData.set(STOPS[i].shops[k].then, C.pink); }
    },
    async watch() { mode = "watch"; me.visible = true; await wait(calm ? 0 : 700); },
    async act(i, act, k, tag, fell) {
      const s = spots[i], sh = s.shops[k];
      if (act === "leave") { await walkTo(0, s.z - 1); return; }
      await walkTo(...front(i, k)); turn(s.side > 0 ? Math.PI / 2 : -Math.PI / 2);
      if (act === "ask") { tagAt(i, k, "?", C.paper, C.ink); return; }
      if (act === "no") { tagAt(i, k, tag, C.ink, C.gold); if (s.stranger) s.stranger.visible = s.card.visible = false; return; }
      if (act !== "pay") return;
      const from = me.position.clone().setY(1.3), to = V(s.side * 6.6, 1.7, s.x(k));
      for (let n = 0; n < 6; n++) { const c = new T.Mesh(coinGeo, coinMat), o = new T.Mesh(coinGeo, coinInk); o.scale.setScalar(1.25); c.add(o); c.rotation.x = Math.PI / 2; c.visible = false; scene.add(c); wait(calm ? 0 : n * 110).then(() => { c.visible = true; return tween(520, q => { c.position.lerpVectors(from, to, q); c.position.y += Math.sin(q * Math.PI) * 1.3; c.rotation.z = q * 9; }); }).then(() => scene.remove(c)); }
      tagAt(i, k, tag, fell ? C.pink : C.paper, fell ? C.paper : C.ink); await wait(calm ? 0 : 900); sh.userData.item.visible = false; u.bag.visible = true;
    },
    async shut(i, text, ai) {
      const k = ai.steps.find(x => x[0] === "pay")[1], sh = spots[i].shops[k].userData; sh.label.userData.draw([[text, .54, C.ink]]); sh.shutter.visible = true; sh.item.visible = true; u.bag.visible = false;
      await tween(420, q => { sh.shutter.scale.y = Math.max(.001, q * q); }); await tween(160, q => { cam.userData.shake = (1 - q) * .12; });
    },
  };
  if (phase !== "intro" && phase !== "end") { mode = "walk"; }

  const target = V(0, 0, 0), look = V(0, 0, 0); let last = performance.now(), offX = 0, offY = 0;
  const frame = t => {
    requestAnimationFrame(frame); if (document.hidden) return; const dt = Math.min(.25, (t - last) / 1000); last = t; if (game.getBoundingClientRect().bottom < 0) return;
    now += dt * 1000; for (const j of [...jobs]) j();
    let vx = 0, vz = 0; const p = me.position;
    if (goal) { const dx = goal.x - p.x, dz = goal.z - p.z, d = Math.hypot(dx, dz), s = 5.5 * dt; if (d <= s) { p.x = goal.x; p.z = goal.z; const r = goal.r; goal = null; r(); } else { vx = dx / d; vz = dz / d; p.x += vx * s; p.z += vz * s; } }
    else if (phase === "walk" && mode === "walk") {
      vx = keys.x + stick.x; vz = keys.z + stick.z; const nz = stop < spots.length ? spots[stop].z : -long;
      if (auto) { vz = -1; vx = Math.max(-1, Math.min(1, -p.x)); }
      const d = Math.hypot(vx, vz); if (d > 1) { vx /= d; vz /= d; }
      const edge = Math.max(3.2, Math.abs(p.x) - 4 * dt); p.x = Math.max(-edge, Math.min(edge, p.x + vx * 7.5 * dt)); p.z = Math.min(4, p.z + vz * 7.5 * dt);
      if (p.z < nz + 1.5) { if (stop < spots.length) arrive(); else finish(); }
    }
    const going = Math.hypot(vx, vz); if (going > .05) face = Math.atan2(vx, vz);
    let da = (face - me.rotation.y) % (Math.PI * 2); if (da > Math.PI) da -= Math.PI * 2; if (da < -Math.PI) da += Math.PI * 2; me.rotation.y += da * Math.min(1, dt * 11);
    step += going * dt * 11; const sw = Math.sin(step) * Math.min(1, going) * .75, idle = calm ? 0 : Math.sin(now / 420);
    u.legs[0].rotation.x = sw; u.legs[1].rotation.x = -sw; u.arms[0].rotation.x = -sw; u.arms[1].rotation.x = sw; u.b.position.y = Math.abs(Math.sin(step)) * .09 * Math.min(1, going); u.head.rotation.z = Math.sin(step) * .05 * going; u.head.position.y = 1.9 + idle * .015;
    const blink = now % 3400 < 130 ? .1 : 1; for (const e of u.eyes) e.scale.y = blink;
    if (!calm) alive.forEach((a, i) => { if (Math.abs(a.getWorldPosition(target).z - p.z) < 40) { a.userData.head.rotation.y = Math.sin(now / 900 + i * 2) * .4; if (!a.userData.y) a.userData.y = a.position.y + 1e-4; a.position.y = a.userData.y + Math.abs(Math.sin(now / 500 + i)) * .04; } });

    // Camera: behind the robot, then through its eyes, then watching it act.
        const shiftX = mode === "intro" && !small() ? -560 : 0, shiftY = mode === "intro" && small() ? $("intro").offsetHeight : 0;
    let wantFov = 52;
    if (mode === "intro") { target.set(2.6, 2.2, small() ? -6 : -4.2); look.set(0, 1.5, 2); }
    else if (mode === "walk" || mode === "rest") { target.set(p.x * .55, 3.5, p.z + (small() ? 7.4 : 6)); look.set(p.x * .75, 1.9, p.z - 5); if (small()) wantFov = 62; }
    else {
      const s = spots[Math.min(stop, spots.length - 1)], extra = STOPS[Math.min(stop, STOPS.length - 1)].shops[0], wide = s.n * SHOPW + (extra.card || extra.stranger ? 3 : .4), shift = extra.card || extra.stranger ? (s.side < 0 ? -1.4 : 1.4) : 0;
      const eyeX = -s.side * 4.4, dist = 4.4 + 6.4; target.set(eyeX, mode === "look" ? 2.4 : 4, s.z + shift); look.set(s.side * 6.4, mode === "look" ? 2.6 : 2.1, s.z + shift);
      const half = Math.max(wide / 2 / dist * vh / vw, 3 / dist); wantFov = Math.max(34, Math.min(88, 2 * Math.atan(half) * 180 / Math.PI));
    }
    const k = snap || calm ? 1 : 1 - Math.exp(-dt * (mode === "walk" ? 7 : 4.2)); snap = false;
    eye.lerp(target, k); aim.lerp(look, k); fov += (wantFov - fov) * k; offX += (shiftX / 2 - offX) * k; offY += (shiftY / 2 - offY) * k;
    me.visible = !(mode === "look" && eye.distanceTo(target) < 3.2);
    cam.position.copy(eye); cam.position.y += cam.userData.shake || 0; cam.fov = fov; cam.setViewOffset(vw, vh, offX, offY, vw, vh); cam.lookAt(aim);
    sun.position.set(p.x + 9, 22, p.z + 12); sun.target.position.set(0, 0, p.z - 4);
    ren.render(scene, cam);
  };
  requestAnimationFrame(frame);
}
world().catch(e => { console.warn("3D view unavailable, using the plain version", e); W = null; if (phase === "walk") walk(); });
