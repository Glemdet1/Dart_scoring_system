// What the party games that draw their own dartboard share: the picture loop, darts that fly in, sparks, and texts.
// Sizes on the board are in mm, as on a real one (170 = the double ring); 200 is the edge of the number ring.
//   var fx = BoardFX(D); fx.start(box, {resize: f, draw: f(dt)}); fx.later(fx.T + 1, f); fx.stop();
window.BoardFX = function (D) {
  "use strict";
  var NUM = D.NUM, me = {T: 0, W: 0, H: 0, R: 0, FLY: .4, shake: 0, busy: 0, view: {x: 0, y: 0, r: 100}}, box, cv, g, raf = 0, last = 0, cb = null;
  var todo = [], parts = [], darts = [], texts = [], arcs = [], waves = [];
  function rnd(a, b) { return a + Math.random() * (b - a); }
  me.rnd = rnd;
  me.few = function (n) { return Math.ceil(n * (FX.calm ? .3 : Perf.few)); };
  me.ease = function (p) { p = Math.max(0, Math.min(1, p)); return p * p * (3 - 2 * p); };
  me.pt = function (n, r) { var a = NUM.indexOf(n) * Math.PI / 10; return [r * Math.sin(a), -r * Math.cos(a)]; };
  me.wedge = function (q, n, r1, r2, more) { var a = (NUM.indexOf(n) * 18 - 90) * Math.PI / 180, w = Math.PI / 20 + (more || 0); q.moveTo(r1 * Math.cos(a - w), r1 * Math.sin(a - w)); q.arc(0, 0, r2, a - w, a + w); q.arc(0, 0, r1, a + w, a - w, true); q.closePath(); };
  me.canvas = function (w, h) { var c = document.createElement("canvas"); c.width = Math.max(1, Math.ceil(w)); c.height = Math.max(1, Math.ceil(h)); return c; };
  me.later = function (t, f) { todo.push({t: t, f: f}); };
  me.board = function (f, c) {                // a square canvas of the whole board; f draws on it in mm (c: take this one again)
    if (c) c.width = c.width; else c = me.canvas(2.1 * me.R, 2.1 * me.R); var q = c.getContext("2d"); q.translate(c.width / 2, c.height / 2); q.scale(me.R / 200, me.R / 200); f(q); return c; };
  me.put = function (c, a) { var s = c.width * 200 / me.R; g.globalAlpha = a == null ? 1 : a; g.drawImage(c, -s / 2, -s / 2, s, s); g.globalAlpha = 1; };
  me.grain = function (q, r, strength) {      // bristles, sand or metal: fine noise over the circle
    var n = me.canvas(256, 256), z = n.getContext("2d"), im = z.createImageData(256, 256), d = im.data, u = me.R / 200;
    for (var i = 0; i < d.length; i += 4) { var v = Math.random(); d[i] = d[i + 1] = d[i + 2] = v > .5 ? 255 : 0; d[i + 3] = Math.abs(v - .5) * strength; }
    z.putImageData(im, 0, 0); q.save(); q.beginPath(); q.arc(0, 0, r, 0, 6.3); q.clip(); q.scale(1 / u, 1 / u); q.fillStyle = q.createPattern(n, "repeat"); q.fillRect(-me.R, -me.R, 2 * me.R, 2 * me.R); q.restore(); };
  me.numbers = function (q, color) {          // color(n) -> [text, background]
    q.textAlign = "center"; q.textBaseline = "middle"; q.font = '700 18px "Segoe UI", sans-serif';
    NUM.forEach(function (n) { var p = me.pt(n, 185), c = color(n); if (c[1]) { q.fillStyle = c[1]; q.beginPath(); q.arc(p[0], p[1], 12.4, 0, 6.3); q.fill(); } q.fillStyle = c[0]; q.fillText(c[2] == null ? n : c[2], p[0], p[1] + 1); }); };
  me.ring = function (q) {                    // the number ring with its shadow
    q.save(); q.shadowColor = "rgba(0,0,0,.75)"; q.shadowBlur = 14 * me.R / 200; q.shadowOffsetY = 6 * me.R / 200; q.fillStyle = "#0b0f15"; q.beginPath(); q.arc(0, 0, 199, 0, 6.3); q.fill(); q.restore();
    var c = q.createLinearGradient(-150, -170, 150, 170); c.addColorStop(0, "#2b3541"); c.addColorStop(.5, "#131a22"); c.addColorStop(1, "#090d12"); q.fillStyle = c; q.beginPath(); q.arc(0, 0, 199, 0, 6.3); q.arc(0, 0, 171.5, 6.3, 0, true); q.fill(); q.lineWidth = 1.6; q.strokeStyle = "#6e7c8a"; q.beginPath(); q.arc(0, 0, 198.4, 0, 6.3); q.stroke(); };
  me.spot = function (label, t) {             // where a dart is on the board; without a place: the middle of its field
    if (t && t.x != null) return [t.x, t.y];
    if (label === "Miss") return [90, 200]; if (label === "25" || label === "Bull 50") return [label === "25" ? 11 : 0, 0];
    var m = label.charAt(0), n = m === "D" || m === "T" ? +label.slice(1) : +label; return me.pt(n, m === "D" ? 166 : m === "T" ? 103 : 134); };

  // ---- effects
  me.add = function (n, make) { for (var i = 0; i < me.few(n) && parts.length < 800; i++) { var p = make(i); p.t = -(p.wait || 0); parts.push(p); } };
  me.sparks = function (x, y, n, v, colors, o) { o = o || {}; me.add(n, function () { var a = rnd(0, 6.3), s = rnd(.15, 1) * v; return {x: x, y: y, vx: Math.cos(a) * s, vy: Math.sin(a) * s - (o.up || 0), r: rnd(.6, 1.6) * (o.size || 1), m: rnd(.4, 1), c: colors[Math.floor(rnd(0, colors.length))], glow: 1, drag: .1, grav: o.grav || 0}; }); };
  me.fireball = function (x, y, s) {
    me.add(1, function () { return {x: x, y: y, vx: 0, vy: 0, r: 60 * s, m: .4, c: "#fff3cf", glow: 1}; });
    me.add(38 * s, function () { var a = rnd(0, 6.3), v = rnd(5, 60) * s; return {x: x, y: y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, r: rnd(5, 13) * s, m: rnd(.4, 1.1), c: ["#fff0b5", "#ffb13d", "#ff6a1f", "#d8321a"][Math.floor(rnd(0, 4))], glow: 1, drag: .06}; });
    me.add(14 * s, function () { return {x: x + rnd(-8, 8), y: y + rnd(-8, 8), vx: rnd(-8, 12), vy: rnd(-26, -6), r: rnd(7, 14) * s, m: rnd(1.4, 3), smoke: 1, c: "#2c2f33", wait: rnd(.1, .5)}; });
    me.sparks(x, y, 26 * s, 190 * s, ["#ffd98a", "#fff"]); me.quake(s); };
  me.quake = function (s) { if (!FX.calm) me.shake = Math.max(me.shake, s); };
  me.wave = function (x, y, r, c, w, m) { waves.push({x: x, y: y, r: r, c: c, w: w || 3, m: m || .6, t: 0}); };
  me.arc = function (a, b, c) { arcs.push({a: a, b: b, c: c, t: 0}); };
  me.say = function (x, y, s, c, size, hold) {  // (the whole text stays inside the picture)
    size = size || 15; g.font = "800 " + size * 1.06 + 'px "Segoe UI", sans-serif'; var m = Math.max(0, Math.min(150, 205 - g.measureText(s).width / 2));
    texts.push({x: Math.max(-m, Math.min(m, x)), y: y, s: s, c: c, z: size, h: hold || 0, t: 0}); };
  me.dart = function (x, y, t, c) { darts.push({x: x, y: y, t: t, c: c}); };
  me.wide = function () { return !matchMedia("(max-width: 900px), (max-aspect-ratio: 1/1)").matches; };      // text beside the board? (as in the style sheets)

  function drawDart(x, y, z, a, c) {          // z: 1 far away in front of the board, 0 in it
    var ox = 46 * z * z, oy = 175 * z * z, L = 34 + 150 * z, dx = .25, dy = .968;
    g.save(); g.globalAlpha = a; g.lineCap = "round"; g.strokeStyle = "rgba(0,0,0,.4)"; g.lineWidth = L * .07; g.beginPath(); g.moveTo(x + 5 + ox * 1.25, y + 5 + oy * .8); g.lineTo(x + 5 + ox * 1.25 + dx * L * .8, y + 5 + oy * .8 + dy * L * .5); g.stroke();
    g.translate(x + ox, y + oy); g.rotate(Math.atan2(dy, dx)); g.fillStyle = "#cfd8e0"; g.beginPath(); g.moveTo(0, 0); g.lineTo(L * .3, -L * .016); g.lineTo(L * .3, L * .016); g.fill();
    var m = g.createLinearGradient(0, -L * .045, 0, L * .045); m.addColorStop(0, "#f4f7fa"); m.addColorStop(.45, "#8b98a4"); m.addColorStop(1, "#3b4650"); g.fillStyle = m; g.beginPath(); g.ellipse(L * .44, 0, L * .17, L * .044, 0, 0, 6.3); g.fill();
    g.strokeStyle = "#20272f"; g.lineWidth = L * .03; g.beginPath(); g.moveTo(L * .6, 0); g.lineTo(L * .8, 0); g.stroke();
    [-1, 1].forEach(function (s) { g.beginPath(); g.moveTo(L * .72, 0); g.quadraticCurveTo(L * .8, s * L * .15, L * .96, s * L * .13); g.lineTo(L, 0); g.closePath(); g.fillStyle = c; g.fill(); g.fillStyle = s > 0 ? "rgba(0,0,0,.32)" : "rgba(255,255,255,.2)"; g.fill(); });
    g.restore();
  }
  function bolt(a, b, c, w) {                 // a jagged line of light between two points [angle, radius] along the board
    var len = Math.hypot(b[1] - a[1], (b[0] - a[0]) * (a[1] + b[1]) / 2), n = Math.max(3, Math.min(9, Math.round(len / 9))), j = Math.min(9, len * .16); g.beginPath(); for (var i = 0; i <= n; i++) { var p = i / n, k = i && i < n ? 1 : 0, t = a[0] + (b[0] - a[0]) * p, r = a[1] + (b[1] - a[1]) * p + k * rnd(-j, j), x = r * Math.sin(t), y = -r * Math.cos(t); if (i) g.lineTo(x, y); else g.moveTo(x, y); }
    g.strokeStyle = c; g.lineWidth = w; g.stroke(); }
  me.effects = function () {                  // call inside me.on(): everything that flies above the board
    g.lineCap = "round"; g.globalCompositeOperation = "lighter";
    waves.forEach(function (w) { var p = w.t / w.m; g.globalAlpha = 1 - p; g.strokeStyle = w.c; g.lineWidth = w.w * (1 - p) + .4; g.beginPath(); g.arc(w.x, w.y, w.r * Math.sqrt(p), 0, 6.3); g.stroke(); });
    arcs.forEach(function (a) { var p = a.t / .32; g.globalAlpha = (1 - p) * .55; bolt(a.a, a.b, a.c, 6); g.globalAlpha = 1 - p; bolt(a.a, a.b, "#fff", 1.7); });
    g.globalCompositeOperation = "source-over";
    parts.forEach(function (p) {
      if (p.t < 0) return; var q = p.t / p.m;
      if (p.smoke) { g.globalAlpha = .42 * Math.min(1, q * 5) * (1 - q); g.fillStyle = p.c; g.beginPath(); g.arc(p.x, p.y, p.r * (1 + 1.9 * q), 0, 6.3); g.fill(); return; }
      if (p.glow) g.globalCompositeOperation = "lighter"; g.globalAlpha = (p.r > 20 ? 1 : .9) * (1 - q); var r = p.r * (p.r > 20 ? .6 + .6 * q : 1 - .5 * q);
      if (r > 3) { var f = g.createRadialGradient(p.x, p.y, 0, p.x, p.y, r); f.addColorStop(0, p.c); f.addColorStop(1, "rgba(120,20,0,0)"); g.fillStyle = f; } else g.fillStyle = p.c;
      g.beginPath(); g.arc(p.x, p.y, r, 0, 6.3); g.fill(); g.globalCompositeOperation = "source-over"; });
    g.globalAlpha = 1;
    darts.forEach(function (d) { var a = me.T - d.t; if (a < 0) return; if (a < me.FLY) drawDart(d.x, d.y, 1 - a / me.FLY, Math.min(1, a * 9), d.c); else { var w = (a - me.FLY - .25) / .5; if (w < 1) drawDart(d.x, d.y, 0, 1 - Math.max(0, w), d.c); } });
  };
  me.marks = function (turn, c) {             // where this turn's darts are
    turn.forEach(function (d, i) { if (d.x == null || d.label === "Miss") return; g.fillStyle = c; g.strokeStyle = "#fff"; g.lineWidth = 1.4; g.beginPath(); g.arc(d.x, d.y, 6.6, 0, 6.3); g.fill(); g.stroke(); g.fillStyle = "#04121c"; g.font = '800 8.5px "Segoe UI", sans-serif'; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText(i + 1, d.x, d.y + .5); }); };
  me.words = function () {
    texts.forEach(function (t) { var z = t.t < .14 ? .5 + t.t * 4 : 1.06, e = 1.8 + t.h; g.globalAlpha = t.t > e - .5 ? Math.max(0, (e - t.t) / .5) : 1; me.text(t.s, t.x, Math.max(-178, t.y - 16 * Math.min(1.8, t.t)), t.z * z, t.c); }); g.globalAlpha = 1; };
  me.text = function (s, x, y, size, c) { g.font = "800 " + size + 'px "Segoe UI", sans-serif'; g.textAlign = "center"; g.textBaseline = "middle"; g.lineJoin = "round"; g.lineWidth = size * .24; g.strokeStyle = "rgba(3,8,14,.86)"; g.strokeText(s, x, y); g.fillStyle = c; g.fillText(s, x, y); };
  me.on = function (f) { g.save(); g.translate(me.view.x, me.view.y); g.scale(me.view.r / 200, me.view.r / 200); f(); g.restore(); };

  function step(list, dt, f) { return list.filter(function (p) { p.t += dt; return f(p, dt); }); }
  function frame(now) {
    raf = requestAnimationFrame(frame); if (!Perf.ready(now, last) || !cb) return;
    var dt = Math.min(.1, (now - last) / 1000), w = box.clientWidth, h = box.clientHeight; last = now; if (!w || !h) return;
    me.T += dt; var q = Math.min(1.5, 1250 / Math.max(w, h)) * Perf.scale, nw = Math.round(w * q), nh = Math.round(h * q);
    if (cv.width !== nw || cv.height !== nh || !me.R) { cv.width = me.W = nw; cv.height = me.H = nh; me.view = cb.place(nw, nh); me.R = Math.round(me.view.r); if (me.R < 10) { me.R = 0; return; } cb.resize(); }
    var ready = todo.filter(function (e) { return me.T >= e.t; }).sort(function (a, b) { return a.t - b.t; }); todo = todo.filter(function (e) { return me.T < e.t; }); ready.forEach(function (e) { e.f(); });
    g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = 1; g.globalCompositeOperation = "source-over"; g.clearRect(0, 0, nw, nh);
    if (me.shake > .02) { g.translate(rnd(-1, 1) * me.shake * nh * .01, rnd(-1, 1) * me.shake * nh * .01); me.shake *= Math.pow(.04, dt); }
    cb.draw(dt);
    parts = step(parts, dt, function (p) { if (p.t < 0) return true; if (p.t > p.m) return false; var f = p.drag ? Math.pow(p.drag, dt) : 1; p.vx *= f; p.vy = p.vy * f + (p.grav || 0) * dt; p.x += p.vx * dt; p.y += p.vy * dt; return true; });
    texts = step(texts, dt, function (t) { return t.t < 1.8 + t.h; }); arcs = step(arcs, dt, function (a) { return a.t < .32; }); waves = step(waves, dt, function (a) { return a.t < a.m; });
    darts = darts.filter(function (d) { return me.T - d.t < me.FLY + 1; });
  }
  me.start = function (el, callbacks) {
    box = el; cv = document.createElement("canvas"); cv.className = "bfx"; el.insertBefore(cv, el.firstChild); me.g = g = cv.getContext("2d"); cb = callbacks; me.R = 0; me.shake = me.busy = 0; todo = []; parts = []; darts = []; texts = []; arcs = []; waves = [];
    cancelAnimationFrame(raf); last = performance.now(); raf = requestAnimationFrame(frame); };
  me.stop = function () { cancelAnimationFrame(raf); raf = 0; cb = null; };
  // the players on the right: name, a big number, and a line under it
  me.players = function (s, f) { return '<div class="opl n' + s.players.length + '">' + s.players.map(function (p, i) { var r = f(i); return '<div class="opp' + (p.active ? " active" : "") + '" style="--c:' + D.HEX[i] + '"><div class="orow"><span class="oname">' + D.esc(p.name) + '</span><span class="osmall">' + r[1] + '</span></div><div class="oscore num">' + r[0] + "</div></div>"; }).join("") + "</div>"; };
  return me;
};
