// Draws the market. No game rules in here.
import * as T from "./three.min.js";

export const C = { gold: "#ffb000", deep: "#f39a00", sand: "#ffd98a", ink: "#14110a", paper: "#fff7e3", pink: "#d3006a", blue: "#1b4fd6", skin: "#a5673f", skin2: "#7d4a2b" };
export const GAP = 21, FRONT = 6.1, SHOPW = 4.7;

const ramp = new T.DataTexture(new Uint8Array([150, 215, 255]), 3, 1, T.RedFormat);
ramp.minFilter = ramp.magFilter = T.NearestFilter; ramp.needsUpdate = true;
const mats = {};
const toon = c => mats[c] ||= new T.MeshToonMaterial({ color: c, gradientMap: ramp });
const flat = c => mats["f" + c] ||= new T.MeshBasicMaterial({ color: c });
const hull = new T.MeshBasicMaterial({ color: C.ink, side: T.BackSide });

// A solid with a drawn outline: the outline is the same shape, a little bigger, inside out.
const solid = (geo, c, size, line = .07) => {
  const m = new T.Mesh(geo, toon(c)); m.castShadow = m.receiveShadow = true;
  if (line) { const o = new T.Mesh(geo, hull); o.scale.set(...size.map(s => 1 + line * 2 / s)); m.add(o); }
  return m;
};
const at = (m, x, y, z, parent) => { m.position.set(x, y, z); parent?.add(m); return m; };
const boxes = {};
const box = (w, h, d, c, line) => solid(boxes[[w, h, d]] ||= new T.BoxGeometry(w, h, d), c, [w, h, d], line);
const cyl = (r, h, c, r2 = r, line) => solid(new T.CylinderGeometry(r2, r, h, 20), c, [r * 2, h, r * 2], line);
const ball = (r, c, line) => solid(new T.SphereGeometry(r, 20, 14), c, [r * 2, r * 2, r * 2], line);
const round = (w, h, d, r, c, line) => {
  const s = new T.Shape(), x = w / 2 - .06, y = h / 2 - .06;
  s.moveTo(-x + r, -y); s.lineTo(x - r, -y); s.quadraticCurveTo(x, -y, x, -y + r); s.lineTo(x, y - r); s.quadraticCurveTo(x, y, x - r, y); s.lineTo(-x + r, y); s.quadraticCurveTo(-x, y, -x, y - r); s.lineTo(-x, -y + r); s.quadraticCurveTo(-x, -y, -x + r, -y);
  const g = new T.ExtrudeGeometry(s, { depth: d - .12, bevelSize: .06, bevelThickness: .06, bevelSegments: 2, curveSegments: 6 }); g.translate(0, 0, -(d - .12) / 2);
  return solid(g, c, [w, h, d], line);
};

// Lettering on a canvas. rows: [text, size, colour, font]
export function board(w, h, bg, rows, { border = 10, px = 128 } = {}) {
  const cv = document.createElement("canvas"); cv.width = w * px; cv.height = h * px;
  const tex = new T.CanvasTexture(cv); tex.colorSpace = T.SRGBColorSpace; tex.anisotropy = 4;
  const m = new T.Mesh(new T.PlaneGeometry(w, h), new T.MeshBasicMaterial({ map: tex }));
  m.userData.draw = (rows, bg2 = bg) => {
    const g = cv.getContext("2d"); g.fillStyle = bg2; g.fillRect(0, 0, cv.width, cv.height);
    if (border) { g.lineWidth = border * 2; g.strokeStyle = C.ink; g.strokeRect(0, 0, cv.width, cv.height); }
    g.textAlign = "center"; g.textBaseline = "alphabetic";
    const total = rows.reduce((n, r) => n + r[1] * 1.12, 0); let y = (cv.height - total * px) / 2;
    for (const [t, size, col, font = "800 X Baloo, sans-serif"] of rows) {
      let s = size * px; g.font = font.replace("X", s + "px");
      const wide = g.measureText(t).width, max = cv.width * .9; if (wide > max) { s *= max / wide; g.font = font.replace("X", s + "px"); }
      y += size * px * 1.12; g.fillStyle = col; g.fillText(t, cv.width / 2, y - size * px * .26);
    }
    tex.needsUpdate = true;
  };
  m.userData.draw(rows); return m;
}
const BODY = "700 X Mukta, sans-serif";
const scallop = (c, w) => {
  const cv = document.createElement("canvas"); cv.width = 512; cv.height = 160; const g = cv.getContext("2d"), n = 6, s = 512 / n;
  for (let i = 0; i < n; i++) { g.beginPath(); g.moveTo(i * s, 0); g.lineTo(i * s, 100); g.arc(i * s + s / 2, 100, s / 2 - 4, Math.PI, 0, true); g.lineTo(i * s + s, 0); g.closePath(); g.fillStyle = i % 2 ? C.paper : c; g.fill(); g.lineWidth = 8; g.strokeStyle = C.ink; g.stroke(); }
  const tex = new T.CanvasTexture(cv); tex.colorSpace = T.SRGBColorSpace;
  return new T.Mesh(new T.PlaneGeometry(w, w * 160 / 512), new T.MeshBasicMaterial({ map: tex, transparent: true, alphaTest: .4, side: T.DoubleSide }));
};

export function person(shirt, skin = C.skin, hair = C.ink) {
  const g = new T.Group();
  at(solid(new T.CapsuleGeometry(.42, .8, 6, 16), shirt, [.84, 1.64, .84]), 0, 1.1, 0, g);
  const head = at(ball(.36, skin), 0, 2.2, 0, g);
  const h = new T.Mesh(new T.SphereGeometry(.4, 18, 10, 0, Math.PI * 2, 0, 1.45), toon(hair)); h.rotation.x = -.35; head.add(h);
  for (const x of [-.13, .13]) at(new T.Mesh(new T.SphereGeometry(.045, 8, 8), flat(C.ink)), x, .02, .345, head);
  g.userData.head = head; return g;
}

const goods = {
  bottle: g => { at(cyl(.24, .9, "#dfe3ea"), 0, .45, 0, g); at(cyl(.14, .2, C.ink), 0, 1, 0, g); },
  earphones: g => { const t = new T.Mesh(new T.TubeGeometry(new T.CatmullRomCurve3([[-.4, .9, 0], [-.35, .3, .1], [0, .15, 0], [.35, .3, .1], [.4, .9, 0]].map(p => new T.Vector3(...p))), 30, .045, 8), toon(C.ink)); g.add(t); for (const x of [-.4, .4]) at(ball(.15, C.ink, 0), x, .95, 0, g); },
  shoes: g => { for (const z of [-.24, .24]) { const s = new T.Group(); at(box(.95, .14, .34, C.paper), 0, .07, 0, s); at(box(.85, .24, .32, C.ink, 0), -.03, .26, 0, s); at(box(.42, .3, .32, C.ink, 0), -.24, .48, 0, s); at(s, 0, 0, z, g); } g.rotation.y = -.7; g.scale.setScalar(1.15); },
  mat: g => { const m = at(cyl(.3, 1.5, "#7b3fc4"), 0, .32, 0, g); m.rotation.z = Math.PI / 2; const e = at(cyl(.1, 1.54, C.ink, .1, 0), 0, .32, 0, g); e.rotation.z = Math.PI / 2; },
  kurta: g => { at(box(.8, 1.15, .16, "#3f74ff"), 0, .75, 0, g); for (const x of [-1, 1]) { const s = at(box(.24, .75, .15, "#3f74ff"), x * .52, .98, 0, g); s.rotation.z = x * .5; } at(box(.05, .5, .18, C.paper, 0), 0, 1.05, 0, g); },
};
export const good = kind => { const g = new T.Group(); goods[kind](g); return g; };

const SHOP = { "Dhaaga": C.blue, "Sasta Bazaar": C.pink, "Kapda Co": C.ink };
// A shop faces +z in its own space.
export function shop(info, item) {
  const g = new T.Group(), c = SHOP[info.n] || info.c, w = SHOPW - .3;
  at(box(w, 4.6, .3, C.paper), 0, 2.3, -2.6, g);
  for (const x of [-1, 1]) at(box(.3, 4.6, 2.8, C.paper), x * (w / 2 - .15), 2.3, -1.3, g);
  at(box(w - .6, .1, 2.2, C.deep, 0), 0, 3.9, -1.4, g);
  at(box(w - .3, 1.25, .7, c), 0, .62, .1, g);
  at(box(w, .18, .95, C.paper), 0, 1.33, .1, g);
  const aw = at(scallop(c, w + .25), 0, 3.62, 1.05, g); aw.rotation.x = -.62;
  const top = at(box(w + .1, 1.05, .35, c), 0, 4.72, .1, g); top.castShadow = false;
  at(board(w - .1, .9, c, [[info.n, .66, C.paper]], { border: 0 }), 0, 4.72, .3, g);
  const keeper = at(person(info.shirt || (c === C.ink ? C.gold : C.paper), info.n === "Dhaaga" ? C.skin2 : C.skin), 1.3, .25, -1.1, g);
  let price;
  if (info.p) {
    const row = p => [[p, .52, C.ink], [info.s, .27, C.ink, BODY]];
    price = at(board(1.95, 1.05, C.paper, row(info.p), { border: 9 }), -w / 2 + 1.15, 2.42, .42, g);
    price.userData.set = (p, bg) => price.userData.draw(row(p).map(r => bg ? [r[0], r[1], C.paper, r[3]] : r), bg);
    at(box(.09, 1, .09, C.ink, 0), -w / 2 + 1.15, 1.75, .3, g);
    const it = at(good(item), .3, 1.42, .25, g); it.scale.multiplyScalar(.85); g.userData.item = it;
  } else for (let i = 0; i < 3; i++) at(i % 2 ? ball(.3, C.pink) : box(.6, .5, .5, C.gold), -1.2 + i * .9, 1.7, .1, g);
  const sh = new T.Group(); // the guard's rolling shutter
  at(box(w - .1, 3.1, .12, C.paper), 0, -1.55, 0, sh);
  for (let y = .3; y < 3; y += .3) if (y < 1.1 || y > 2) at(box(w - .1, .05, .16, C.ink, 0), 0, -y, 0, sh);
  const label = at(board(w - .5, .9, C.paper, [["", .5, C.ink]], { border: 0 }), 0, -1.55, .09, sh);
  at(sh, 0, 4.2, .72, g); sh.scale.y = .001; sh.visible = false;
  Object.assign(g.userData, { keeper, price, shutter: sh, label });
  return g;
}

export function robot() {
  const g = new T.Group(), b = new T.Group(); g.add(b);
  const legs = [-.24, .24].map(x => { const l = new T.Group(); at(box(.16, .45, .18, C.ink, 0), 0, -.22, 0, l); at(box(.3, .13, .42, C.ink, 0), 0, -.45, .06, l); return at(l, x, .52, 0, b); });
  at(round(1, .9, .66, .16, C.paper), 0, .98, 0, b);
  const front = at(board(.5, .5, C.paper, [["₹", .46, C.ink]], { border: 0 }), 0, 1, .345, b); front.renderOrder = 1;
  const back = at(board(.72, .5, C.gold, [["AI", .4, C.ink]], { border: 9 }), 0, 1, -.36, b); back.rotation.y = Math.PI;
  const arms = [-1, 1].map(s => { const a = new T.Group(); at(cyl(.075, .6, C.ink, .075, 0), 0, -.3, 0, a); at(ball(.12, C.pink, .03), 0, -.62, 0, a); a.rotation.z = s * .16; return at(a, s * .62, 1.28, 0, b); });
  const head = at(new T.Group(), 0, 1.9, 0, b);
  head.add(round(1.24, .92, .8, .24, C.paper));
  at(round(.94, .54, .1, .16, C.ink, 0), 0, 0, .4, head);
  const eyes = [-.2, .2].map(x => at(new T.Mesh(new T.SphereGeometry(.09, 14, 10), flat(C.gold)), x, 0, .46, head));
  at(cyl(.035, .36, C.ink, .035, 0), 0, .62, 0, head); const tip = at(ball(.12, C.pink, .03), 0, .84, 0, head);
  const bag = at(new T.Group(), 0, -.72, 0, arms[1]); at(box(.5, .55, .24, C.blue), 0, -.32, 0, bag); bag.visible = false;
  Object.assign(g.userData, { b, legs, arms, head, eyes, tip, bag }); return g;
}

const bunting = (z, scene) => {
  const p = new T.CatmullRomCurve3([[-7.5, 6.6, z], [0, 5.4, z], [7.5, 6.6, z]].map(v => new T.Vector3(...v)));
  scene.add(new T.Line(new T.BufferGeometry().setFromPoints(p.getPoints(24)), new T.LineBasicMaterial({ color: C.ink })));
  const s = new T.Shape(); s.moveTo(-.34, 0); s.lineTo(.34, 0); s.lineTo(0, -.72);
  const geo = bunting.g ||= new T.ExtrudeGeometry(s, { depth: .03, bevelEnabled: false });
  for (let i = 1; i < 16; i++) { const m = new T.Mesh(geo, flat([C.pink, C.paper, C.blue, C.ink][i % 4])); m.position.copy(p.getPoint(i / 16)); scene.add(m); }
};
const rick = () => {
  const g = new T.Group(); at(box(1.9, .9, 3, C.ink), 0, .95, 0, g); at(box(1.8, 1.1, 1.9, C.paper), 0, 1.9, -.4, g); at(box(2, .22, 2.6, C.ink), 0, 2.55, -.25, g);
  at(box(1.5, .7, .06, C.blue, 0), 0, 2, 1.1 - .5, g); at(ball(.18, C.gold, .04), 0, 1.15, 1.6, g);
  for (const [x, z] of [[-.85, -1], [.85, -1], [0, 1.2]]) { const w = at(cyl(.42, .28, C.ink), x, .42, z, g); w.rotation.z = Math.PI / 2; at(cyl(.16, .3, C.paper, .16, 0), 0, 0, 0, w); } return g;
};
const cow = () => {
  const g = new T.Group(); at(round(1.9, 1, .85, .3, C.paper), 0, 1.25, 0, g); at(box(.6, .5, .9, C.ink, 0), -.2, 1.42, 0, g);
  for (const x of [-.65, .65]) for (const z of [-.26, .26]) at(box(.2, .85, .2, C.paper), x, .42, z, g);
  const h = at(new T.Group(), 1.25, 1.75, 0, g); h.add(round(.75, .62, .55, .18, C.paper)); at(box(.3, .34, .5, C.pink, .04), .36, -.12, 0, h);
  for (const z of [-1, 1]) { at(cyl(.07, .4, C.ink, .02, 0), -.1, .46, z * .2, h); at(new T.Mesh(new T.SphereGeometry(.05, 8, 8), flat(C.ink)), .18, .1, z * .29, h); } g.userData.head = h; return g;
};

export function market(stops) {
  const scene = new T.Scene(), long = GAP * (stops.length + 1); scene.background = new T.Color(C.gold); scene.fog = new T.Fog(C.gold, 26, 78);
  scene.add(new T.HemisphereLight("#ffffff", "#ffdca0", 1.25));
  const sun = new T.DirectionalLight("#ffffff", 1.75); sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048);
  Object.assign(sun.shadow.camera, { left: -17, right: 17, top: 20, bottom: -20, far: 70 }); sun.shadow.normalBias = .05; scene.add(sun, sun.target);
  const ground = at(new T.Mesh(new T.PlaneGeometry(90, long + 140), toon(C.sand)), 0, 0, -long / 2, scene); ground.rotation.x = -Math.PI / 2; ground.receiveShadow = true;
  const lane = at(new T.Mesh(new T.PlaneGeometry(8.6, long + 60), toon("#ffe9b8")), 0, .01, -long / 2, scene); lane.rotation.x = -Math.PI / 2; lane.receiveShadow = true;
  const alive = [], spots = [], taken = [];
  stops.forEach((st, i) => {
    const side = i % 2 ? 1 : -1, z = -GAP * (i + 1), n = st.shops.length, g = new T.Group(), shops = [];
    st.shops.forEach((s, k) => { const m = shop(s, st.item); at(m, (k - (n - 1) / 2) * SHOPW, 0, 0, g); shops.push(m); alive.push(m.userData.keeper); });
    const sp = { side, z, shops, group: g, n };
    const s0 = st.shops[0];
    if (s0.card) { const [t, ...rest] = s0.card; const c = at(board(2.5, 1.75, C.pink, [[t, .3, C.paper], ...rest.map(r => [r, .34, C.paper, BODY])], { border: 9 }), 3.75, 2.2, .7, g); c.rotation.y = -.18; at(box(.12, 1.4, .12, C.ink, 0), 3.75, .7, .62, g); }
    if (s0.stranger) { const p = at(person(C.pink, C.skin2), 3.9, 0, .6, g); p.rotation.y = -.35; alive.push(p); sp.stranger = p; const c = at(board(2.7, 1.8, C.ink, [[s0.stranger[0], .3, C.gold], ...s0.stranger.slice(1).map(r => [r, .32, C.paper, BODY])], { border: 0 }), 3.8, 3.75, .75, g); c.rotation.y = -.18; sp.card = c; }
    at(g, side * (FRONT + .6), 0, z, scene); g.rotation.y = side < 0 ? Math.PI / 2 : -Math.PI / 2;
    // Where local x points in the world, so the game can find each shop.
    sp.x = k => z + (side < 0 ? -1 : 1) * (k - (n - 1) / 2) * SHOPW;
    taken.push([side, z, n * SHOPW / 2 + (s0.card || s0.stranger ? 3 : .6)]); spots.push(sp);
  });
  // Filler: other shops, buildings, people.
  let r = 7; const rnd = () => (r = r * 16807 % 2147483647) / 2147483647;
  const names = ["Chai", "Phool", "Mithai", "Chashma", "Kitab", "Paan", "Chappal", "Bartan", "Sabzi", "Topi"], cols = [C.pink, C.blue, C.ink, C.pink, C.blue]; let q = 0;
  for (const side of [-1, 1]) for (let z = 6; z > -long - 16; z -= 5.2) {
    const tall = 7 + rnd() * 6, b = box(5.8, tall, 5, rnd() > .5 ? C.deep : "#ffc23d"); b.castShadow = false; at(b, side * 13.4, tall / 2, z, scene);
    for (let y = 6; y < tall - .8; y += 1.9) for (const dz of [-1.2, 1.2]) at(box(.12, 1, .8, C.ink, 0), side * 10.45, y, z + dz, scene).castShadow = false;
    if (taken.some(([s, tz, w]) => s === side && Math.abs(tz - z) < w + 2.6) || z < -long + 6) continue;
    const s = shop({ n: names[q % 10], c: cols[q % 5], shirt: [C.paper, C.gold, C.pink][q % 3] }, null); q++; alive.push(s.userData.keeper);
    at(s, side * (FRONT + .9), 0, z, scene); s.rotation.y = side < 0 ? Math.PI / 2 : -Math.PI / 2;
  }
  for (let z = 0; z > -long; z -= 7) bunting(z, scene);
  const place = (m, x, z, ry = 0) => { at(m, x, 0, z, scene); m.rotation.y = ry; return m; };
  stops.forEach((_, i) => { const s = i % 2 ? 1 : -1, z = -GAP * (i + 1);
    alive.push(place(person([C.pink, C.blue, C.paper][i % 3], i % 2 ? C.skin : C.skin2), s * 4.7, z + 10.4, -s * 1.2), place(person([C.paper, C.pink, C.blue][i % 3]), s * 4.9, z + 11.9, -s * 2.2)); });
  place(rick(), -4.4, -GAP * 1.5 - 1.5, .1); place(rick(), 4.5, -GAP * 4.5, Math.PI - .1);
  const c = place(cow(), -4.6, -GAP * 3.5 + 1, .5); alive.push(c);
  // Home, at the end of the lane.
  const home = new T.Group(); at(box(9, 6.5, 5, C.paper), 0, 3.25, -2.5, home); at(box(10, .6, 6, C.pink), 0, 6.7, -2.4, home); at(box(2.2, 3.6, .2, C.blue), 0, 1.8, .1, home); at(board(3.4, 1, C.ink, [["Home", .74, C.gold]], { border: 0 }), 0, 4.8, .06, home);
  for (const x of [-3, 3]) at(box(1.5, 1.6, .16, C.ink, .05), x, 2.8, .08, home); at(home, 0, 0, -long - 3, scene);
  return { scene, sun, spots, alive, long };
}
export { T };
