// Battleships (the rules are in dartcounter/ships.py). Two dartboards float on the sea, one per player: the big one is being fired at.
// A number that is hit breaks away, and the water under it shows whether there was a ship. The sea is drawn by water.js.
// Sizes on a board are in mm, as on a real one (170 = the double ring); 200 is the edge of the number ring.
window.PARTY = window.PARTY || {};
window.PARTY.ships = function (D) {
  "use strict";
  var HEX = D.HEX, NUM = D.NUM, esc = D.esc, FLY = .42;
  var box, cv, g, sea, card, raf = 0, last = 0, T = 0, W = 0, H = 0, R = 0, st = null;
  var F = [], view = [], layer = [], tex = null, ship = null, wreck = null, shown = 0;       // F[sea][number] = {at, ship}: opened (at = when)
  var todo = [], parts = [], chunks = [], darts = [], shells = [], texts = [], shake = 0, busy = 0, pick = null;

  function rnd(a, b) { return a + Math.random() * (b - a); }
  function ease(p) { p = Math.max(0, Math.min(1, p)); return p * p * (3 - 2 * p); }
  function pt(n, r) { var a = NUM.indexOf(n) * Math.PI / 10; return [r * Math.sin(a), -r * Math.cos(a)]; }
  function later(t, f) { todo.push({t: t, f: f}); }
  function isOpen(k, n) { var f = F[k][n]; return !!f && T >= f.at; }
  function wedge(q, n, r1, r2, more) { var a = (NUM.indexOf(n) * 18 - 90) * Math.PI / 180, w = Math.PI / 20 + (more || 0); q.moveTo(r1 * Math.cos(a - w), r1 * Math.sin(a - w)); q.arc(0, 0, r2, a - w, a + w); q.arc(0, 0, r1, a + w, a - w, true); q.closePath(); }
  function canvas(w, h) { var c = document.createElement("canvas"); c.width = Math.ceil(w); c.height = Math.ceil(h); return c; }

  // ---- pictures made once per size: the whole dartboard, and a battleship from above
  function makeBoard() {
    tex = canvas(2.14 * R, 2.14 * R); var q = tex.getContext("2d"), u = R / 200; q.translate(tex.width / 2, tex.height / 2); q.scale(u, u);
    NUM.forEach(function (n, i) {
      var dark = i % 2 === 0;
      [[15, 171, dark ? "#1d2127" : "#e6dabd"], [99, 107, dark ? "#bf352b" : "#1d8f50"], [162, 170, dark ? "#bf352b" : "#1d8f50"]].forEach(function (b) { q.beginPath(); wedge(q, n, b[0], b[1], .003); q.fillStyle = b[2]; q.fill(); });
    });
    q.beginPath(); q.arc(0, 0, 15.9, 0, 6.3); q.fillStyle = "#1d8f50"; q.fill(); q.beginPath(); q.arc(0, 0, 6.35, 0, 6.3); q.fillStyle = "#bf352b"; q.fill();
    var no = canvas(256, 256), z = no.getContext("2d"), im = z.createImageData(256, 256), d = im.data;       // the bristles
    for (var i = 0; i < d.length; i += 4) { var v = Math.random(); d[i] = d[i + 1] = d[i + 2] = v > .5 ? 255 : 0; d[i + 3] = Math.abs(v - .5) * 74; }
    z.putImageData(im, 0, 0); q.save(); q.beginPath(); q.arc(0, 0, 170, 0, 6.3); q.clip(); q.scale(1 / u, 1 / u); q.fillStyle = q.createPattern(no, "repeat"); q.fillRect(-R, -R, 2 * R, 2 * R); q.restore();
    var l = q.createRadialGradient(-60, -80, 10, 0, 0, 180); l.addColorStop(0, "rgba(255,255,255,.13)"); l.addColorStop(.6, "rgba(0,0,0,0)"); l.addColorStop(1, "rgba(0,0,0,.34)"); q.fillStyle = l; q.beginPath(); q.arc(0, 0, 170, 0, 6.3); q.fill();
    [["rgba(0,0,0,.5)", 1.9], ["#aeb8c2", .8]].forEach(function (s) {
      q.strokeStyle = s[0]; q.lineWidth = s[1]; [6.35, 15.9, 99, 107, 162, 170].forEach(function (r) { q.beginPath(); q.arc(0, 0, r, 0, 6.3); q.stroke(); });
      NUM.forEach(function (n, i) { var a = (i * 18 + 9) * Math.PI / 180; q.beginPath(); q.moveTo(15.9 * Math.sin(a), -15.9 * Math.cos(a)); q.lineTo(170 * Math.sin(a), -170 * Math.cos(a)); q.stroke(); });
    });
  }
  function makeShip() {
    ship = canvas(440, 110); var q = ship.getContext("2d"); q.translate(220, 55);
    function hull(k) { q.beginPath(); q.moveTo(212 * k, 0); q.bezierCurveTo(150 * k, -26 * k, 90, -46 * k, 10, -46 * k); q.lineTo(-150, -42 * k); q.quadraticCurveTo(-206 * k, -34 * k, -208 * k, 0); q.quadraticCurveTo(-206 * k, 34 * k, -150, 42 * k); q.lineTo(10, 46 * k); q.bezierCurveTo(90, 46 * k, 150 * k, 26 * k, 212 * k, 0); q.closePath(); }
    var a = q.createLinearGradient(0, -48, 0, 48); a.addColorStop(0, "#8d9aa6"); a.addColorStop(.5, "#5d6a76"); a.addColorStop(1, "#2e3842"); hull(1); q.fillStyle = a; q.fill(); q.lineWidth = 3; q.strokeStyle = "#1b232b"; q.stroke();
    hull(.86); q.fillStyle = "#8a7658"; q.fill(); q.save(); q.clip(); q.strokeStyle = "rgba(40,28,14,.38)"; q.lineWidth = 1.4; for (var y = -44; y < 46; y += 6) { q.beginPath(); q.moveTo(-210, y); q.lineTo(210, y); q.stroke(); } q.restore();
    function block(x, y, w, h, c, r) { q.fillStyle = "rgba(0,0,0,.4)"; q.beginPath(); q.roundRect ? q.roundRect(x - w / 2 + 5, y - h / 2 + 6, w, h, r) : q.rect(x - w / 2 + 5, y - h / 2 + 6, w, h); q.fill();
      var b = q.createLinearGradient(0, y - h / 2, 0, y + h / 2); b.addColorStop(0, c[0]); b.addColorStop(1, c[1]); q.fillStyle = b; q.beginPath(); q.roundRect ? q.roundRect(x - w / 2, y - h / 2, w, h, r) : q.rect(x - w / 2, y - h / 2, w, h); q.fill(); q.lineWidth = 1.5; q.strokeStyle = "rgba(10,16,22,.75)"; q.stroke(); }
    function turret(x, s) { q.lineCap = "round"; [-9, 9].forEach(function (y) { q.strokeStyle = "rgba(0,0,0,.4)"; q.lineWidth = 7; q.beginPath(); q.moveTo(x + 5, y + 6); q.lineTo(x + 58 * s + 5, y + 6); q.stroke(); q.strokeStyle = "#4b5762"; q.lineWidth = 6; q.beginPath(); q.moveTo(x, y); q.lineTo(x + 58 * s, y); q.stroke(); q.strokeStyle = "#a3b0bb"; q.lineWidth = 1.6; q.beginPath(); q.moveTo(x, y - 1.5); q.lineTo(x + 57 * s, y - 1.5); q.stroke(); });
      block(x - 3 * s, 0, 40, 42, ["#a4b1bc", "#525f6b"], 12); }
    block(-14, 0, 128, 52, ["#93a0ac", "#56636f"], 9); turret(66, 1); turret(110, 1); turret(-122, -1);
    block(20, 0, 44, 38, ["#c3cdd6", "#76838f"], 8); block(-30, 0, 34, 24, ["#3a444e", "#1c232a"], 12); block(-62, 0, 26, 20, ["#3a444e", "#1c232a"], 10);
    q.fillStyle = "#e9eef2"; q.fillRect(14, -12, 5, 24); q.strokeStyle = "#dfe6ec"; q.lineWidth = 2; q.beginPath(); q.moveTo(28, -17); q.lineTo(28, 17); q.stroke();
    wreck = canvas(440, 110); q = wreck.getContext("2d"); q.drawImage(ship, 0, 0); q.globalCompositeOperation = "source-atop"; q.fillStyle = "rgba(20,96,128,.42)"; q.fillRect(0, 0, 440, 110); q.fillStyle = "rgba(5,8,10,.36)"; for (var i = 0; i < 9; i++) { q.beginPath(); q.arc(rnd(40, 400), rnd(20, 90), rnd(9, 26), 0, 6.3); q.fill(); }
  }
  // What still floats of a board: the number ring, the closed numbers and the bull. Drawn again only when a number opens.
  function draw(k) {
    var L = layer[k], q, u = R / 200, shut = NUM.filter(function (n) { return !isOpen(k, n); });
    if (!L || L.width !== tex.width) { L = layer[k] = canvas(tex.width, tex.width); } else L.getContext("2d").clearRect(0, 0, L.width, L.width);
    L.old = false; q = L.getContext("2d"); q.save(); q.translate(L.width / 2, L.width / 2); q.scale(u, u);
    q.save(); q.shadowColor = "rgba(0,8,14,.7)"; q.shadowBlur = 12 * u; q.shadowOffsetX = 3.5 * u; q.shadowOffsetY = 6 * u; q.fillStyle = "#0c1118";
    q.beginPath(); q.arc(0, 0, 199, 0, 6.3); q.arc(0, 0, 170.5, 6.3, 0, true); q.fill();
    q.beginPath(); shut.forEach(function (n) { wedge(q, n, 15, 170.5); }); q.moveTo(16, 0); q.arc(0, 0, 16, 0, 6.3); q.fill(); q.restore();
    q.save(); q.beginPath(); shut.forEach(function (n) { wedge(q, n, 15, 170.5, .002); }); q.moveTo(16, 0); q.arc(0, 0, 16.6, 0, 6.3); q.clip(); q.drawImage(tex, -tex.width / 2 / u, -tex.width / 2 / u, tex.width / u, tex.width / u); q.restore();
    var ringc = q.createLinearGradient(-150, -170, 150, 170); ringc.addColorStop(0, "#2b3541"); ringc.addColorStop(.5, "#131a22"); ringc.addColorStop(1, "#090d12"); q.fillStyle = ringc; q.beginPath(); q.arc(0, 0, 199, 0, 6.3); q.arc(0, 0, 171.5, 6.3, 0, true); q.fill();
    q.lineWidth = 1.6; q.strokeStyle = "#6e7c8a"; q.beginPath(); q.arc(0, 0, 198.4, 0, 6.3); q.stroke();
    NUM.forEach(function (n, i) {                                             // the cut edge of the board where a neighbour is gone
      var m = NUM[(i + 1) % 20], a = isOpen(k, n), b = isOpen(k, m); if (a === b) return;
      var w = (i * 18 + 9 - 90) * Math.PI / 180; q.strokeStyle = "#b08d57"; q.lineWidth = 2.6; q.beginPath(); q.moveTo(16 * Math.cos(w), 16 * Math.sin(w)); q.lineTo(170 * Math.cos(w), 170 * Math.sin(w)); q.stroke();
    });
    q.textAlign = "center"; q.textBaseline = "middle"; q.font = '700 18px "Segoe UI", sans-serif';
    NUM.forEach(function (n) { var p = pt(n, 185), f = isOpen(k, n) && F[k][n]; if (f && f.ship) { q.fillStyle = "#d8452b"; q.beginPath(); q.arc(p[0], p[1], 12.4, 0, 6.3); q.fill(); } q.fillStyle = f ? (f.ship ? "#fff" : "#4f7f97") : "#eef3f8"; q.fillText(n, p[0], p[1] + 1); });
    q.restore();
  }
  function battleship(n, a, alpha) {                                          // a: seconds since it was hit, or null for a ship that got away
    var p = pt(n, 112), s = a == null ? 0 : ease((a - 1.3) / 2.8), l = 116, h = l / 4;
    g.save(); g.translate(p[0], p[1]); g.rotate((NUM.indexOf(n) * 18 - 90) * Math.PI / 180); g.scale(1 - .1 * s, 1 - .1 * s);
    if (a != null && a < 1) g.rotate(Math.sin(a * 40) * .05 * (1 - a));
    [0, 1].forEach(function (o) {                                             // it breaks in two while it goes down
      g.save(); g.translate(o ? 4 * s : -3 * s, 0); g.rotate((o ? .2 : -.15) * s);
      [[ship, 1 - s], [wreck, s]].forEach(function (i) { if (i[1] > 0) { g.globalAlpha = alpha * (i[0] === wreck ? .95 * i[1] : i[1]); g.drawImage(i[0], o * 220, 0, 220, 110, o ? 0 : -l / 2, -h / 2, l / 2, h); } }); g.restore(); });
    g.restore(); g.globalAlpha = 1;
  }

  // ---- effects. Everything is in mm on board k, so it moves along when the boards change places
  function few(n) { return Math.ceil(n * (FX.calm ? .3 : Perf.few)); }
  function add(k, n, o) { for (var i = 0; i < few(n) && parts.length < 700; i++) { var p = o(); p.k = k; p.t = -(p.wait || 0); parts.push(p); } }
  function wave(k, x, y, s) { var v = view[k]; if (v && sea) sea.splash((v.x + x * v.r / 200) / W, (v.y + y * v.r / 200) / H, s * v.r / R); }
  function splash(k, x, y, s) {
    wave(k, x, y, s); setTimeout(function () { wave(k, x, y, s * .6); }, 170);
    add(k, 46 * s, function () { var a = rnd(0, 6.3), v = rnd(8, 62) * s; return {x: x, y: y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, z: 0, vz: rnd(50, 150) * Math.sqrt(s), r: rnd(.9, 2.7), m: 1.5, c: "#e8f7ff", drop: 1}; });
    add(k, 3, function () { return {x: x, y: y, vx: 0, vy: 0, r: 4, m: rnd(.7, 1.3), c: "#dff4ff", ring: rnd(18, 40) * s}; });
    add(k, 14, function () { return {x: x + rnd(-7, 7) * s, y: y + rnd(-7, 7) * s, vx: rnd(-5, 5), vy: rnd(-5, 5), r: rnd(3, 7) * s, m: rnd(.8, 1.8), c: "#eefaff", foam: 1}; });
  }
  function blast(k, x, y, s) {
    add(k, 1, function () { return {x: x, y: y, vx: 0, vy: 0, r: 58 * s, m: .38, c: "#fff3cf", flash: 1}; });
    add(k, 42 * s, function () { var a = rnd(0, 6.3), v = rnd(5, 56) * s; return {x: x, y: y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, r: rnd(5, 13) * s, m: rnd(.4, 1.1), c: ["#fff0b5", "#ffb13d", "#ff6a1f", "#d8321a"][Math.floor(rnd(0, 4))], fire: 1, drag: .06}; });
    add(k, 26 * s, function () { var a = rnd(0, 6.3), v = rnd(60, 190) * s; return {x: x, y: y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, r: rnd(.6, 1.5), m: rnd(.4, 1), c: "#ffd98a", fire: 1, drag: .12}; });
    add(k, 16 * s, function () { return {x: x + rnd(-8, 8), y: y + rnd(-8, 8), vx: rnd(4, 20), vy: rnd(-24, -4), r: rnd(6, 13) * s, m: rnd(1.6, 3.4), smoke: 1, wait: rnd(.1, .5)}; });
    if (!FX.calm) shake = Math.max(shake, s);
  }
  function crumble(k, n, x, y) {                                              // the plate breaks into pieces that drift apart and go under
    var a0 = NUM.indexOf(n) * 18 - 9, cut = [16, rnd(48, 60), rnd(80, 92), rnd(108, 116), rnd(134, 142), 170];
    for (var i = 0; i < cut.length - 1; i++) { var m = i === 0 ? 1 : i < 3 ? 2 : 3, sk = rnd(-1.6, 1.6);
      for (var j = 0; j < m; j++) { var b0 = a0 + 18 * j / m + (j ? sk : 0), b1 = a0 + 18 * (j + 1) / m + (j < m - 1 ? sk : 0), c = [], e = 0, f = 0;
        [[cut[i], b0], [cut[i + 1], b0], [cut[i + 1], b1], [cut[i], b1]].forEach(function (p, w) { var r = p[0] + (w === 1 || w === 2 ? (i < 4 ? rnd(-3, 3) : 0) : 0), t = p[1] * Math.PI / 180; c.push([r * Math.sin(t), -r * Math.cos(t)]); });
        c.forEach(function (p) { e += p[0] / 4; f += p[1] / 4; }); var dx = e - x, dy = f - y, L = Math.max(14, Math.hypot(dx, dy)), v = 900 / (L + 18) + rnd(1, 9);
        chunks.push({k: k, c: c, x: e, y: f, ox: e, oy: f, vx: dx / L * v, vy: dy / L * v, w: rnd(-1.6, 1.6), t: 0, m: rnd(.9, 1.7)}); } }
  }
  function say(k, x, y, t, c, big) {
    if (big) { var o = texts.filter(function (e) { return e.big; }); texts = texts.filter(function (e) { return !e.big; }); big = o.length ? o[0].big + 1 : 1; if (big > 1) { t = big + " SHIPS SUNK!"; x = (x + o[0].x) / 2; y = Math.min(y, o[0].y); } }      // one text for all of them
    texts.push({k: k, x: x, y: y, s: t, c: c, big: big, t: 0}); }

  function open(k, n, x, y, isShip, quiet) {                                  // number n of board k opens now, hit at x, y
    layer[k].old = true; crumble(k, n, x, y); wave(k, x, y, .9);
    var p = pt(n, 112);
    if (isShip) {
      Sound.play("ship_sunk"); blast(k, p[0], p[1], 1.15); say(k, p[0], p[1] - 22, "SHIP SUNK!", "#ffd76a", 1);
      later(T + .32, function () { var q = pt(n, 140); blast(k, q[0], q[1], .7); }); later(T + .62, function () { var q = pt(n, 84); blast(k, q[0], q[1], .8); });
      later(T + 1.5, function () { splash(k, p[0], p[1], .8); }); later(T + 2.4, function () { splash(k, p[0], p[1], .6); });
    } else { Sound.play("ship_hit", quiet ? .6 : 1); if (!FX.calm) shake = Math.max(shake, .25);
      add(k, 26, function () { var a = rnd(0, 6.3), v = rnd(10, 70); return {x: x, y: y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, r: rnd(.7, 2), m: rnd(.4, .9), c: ["#d9c79c", "#2a2f36", "#b08d57"][Math.floor(rnd(0, 3))], drag: .1}; }); }
  }
  // One dart: it flies in, and what it hits happens one after the other. Returns when it is over
  function shoot(k, d, spot, t0, color, fresh) {
    var first = d.aim[0], miss = d.label === "Miss", bull = d.label === "25" || d.label === "Bull 50", x, y, t = t0 + FLY, wasOpen = first != null && d.opened.indexOf(first) < 0;
    if (spot && spot.x != null) { x = spot.x; y = spot.y; } else if (first != null && !bull) { var c = pt(first, 134); x = c[0]; y = c[1]; } else { x = miss ? 90 : 0; y = miss ? 200 : 0; }
    if (miss) { var r = Math.hypot(x, y) || 1, f = Math.min(232, Math.max(212, r)) / r; x *= f; y *= f; }       // beside the board there is only sea
    darts.push({k: k, x: x, y: y, t: t0, c: color, wet: miss || (wasOpen && !bull)});
    if (miss || (wasOpen && !bull)) later(t, function () { Sound.play("ship_splash"); splash(k, x, y, 1); say(k, x, y - 16, miss ? "Miss" : "Splash!", miss ? "#c5d3df" : "#a5e6ff"); });
    else if (!bull && !d.sunk.length) later(t, function () { say(k, x, y - 16, "Nothing there", "#e6eef5"); });
    if (bull) later(t, function () { Sound.play("ship_hit"); if (!d.aim.length) say(k, 0, -20, "Nothing left to hit", "#e6eef5"); });
    d.aim.forEach(function (n, i) {
      var at = bull ? t + .75 + .5 * i : t + .3 * i, p = pt(n, i || bull ? 112 : 0), px = i || bull ? p[0] : x, py = i || bull ? p[1] : y;
      if (bull) later(at - .6, function () { shells.push({k: k, x: px, y: py, t: T, d: .6}); });
      if (fresh.indexOf(n) >= 0) { F[k][n] = {at: at, ship: d.sunk.indexOf(n) >= 0}; later(at, function () { if (F[k][n]) open(k, n, px, py, F[k][n].ship, i > 0); }); }
      else if (i && d.opened.indexOf(n) < 0) later(at, function () { splash(k, px, py, .55); Sound.play("ship_splash", .5); });
      busy = Math.max(busy, at + (d.sunk.indexOf(n) >= 0 ? 1.9 : .8));
    });
    busy = Math.max(busy, t + .8);
    return Math.max(t + .35, t + (bull ? .75 : 0) + .3 * d.aim.length);
  }

  // ---- drawing
  function place(k) {                                                         // where board k belongs: [x, y, radius]
    var wide = W > H * 1.12, big = k === shown;
    if (wide) { var r = Math.min(H * .455, W * .335), q = Math.min((W - 2 * r - W * .075) / 2, H * .25); return big ? [r + W * .02, H * .5, r] : [W - q - W * .02, H - q - H * .085, q]; }
    var b = Math.min(W * .475, H * .37), s = Math.min(W * .235, H * .165); return big ? [W * .5, H * .08 + b, b] : [W - s - W * .03, H - s - H * .015, s];
  }
  function dart(x, y, z, a, c) {                                              // z: 1 far away in front of the board, 0 in it
    var ox = 46 * z * z, oy = 175 * z * z, L = 34 + 150 * z, dx = .25, dy = .968, X = x + ox, Y = y + oy;
    g.save(); g.globalAlpha = a; g.lineCap = "round";
    g.strokeStyle = "rgba(0,0,0,.35)"; g.lineWidth = L * .07; g.beginPath(); g.moveTo(x + 5 + ox * 1.25, y + 5 + oy * .8); g.lineTo(x + 5 + ox * 1.25 + dx * L * .8, y + 5 + oy * .8 + dy * L * .5); g.stroke();
    g.translate(X, Y); g.rotate(Math.atan2(dy, dx));
    g.fillStyle = "#cfd8e0"; g.beginPath(); g.moveTo(0, 0); g.lineTo(L * .3, -L * .016); g.lineTo(L * .3, L * .016); g.fill();
    var m = g.createLinearGradient(0, -L * .045, 0, L * .045); m.addColorStop(0, "#f4f7fa"); m.addColorStop(.45, "#8b98a4"); m.addColorStop(1, "#3b4650"); g.fillStyle = m; g.beginPath(); g.ellipse(L * .44, 0, L * .17, L * .044, 0, 0, 6.3); g.fill();
    g.strokeStyle = "rgba(20,28,36,.6)"; g.lineWidth = L * .008; for (var i = 0; i < 6; i++) { g.beginPath(); g.moveTo(L * (.36 + i * .032), -L * .038); g.lineTo(L * (.36 + i * .032), L * .038); g.stroke(); }
    g.strokeStyle = "#20272f"; g.lineWidth = L * .03; g.beginPath(); g.moveTo(L * .6, 0); g.lineTo(L * .8, 0); g.stroke();
    [-1, 1].forEach(function (s) { g.beginPath(); g.moveTo(L * .72, 0); g.quadraticCurveTo(L * .8, s * L * .15, L * .96, s * L * .13); g.lineTo(L, 0); g.closePath(); g.fillStyle = c; g.fill(); g.fillStyle = s > 0 ? "rgba(0,0,0,.32)" : "rgba(255,255,255,.2)"; g.fill(); });
    g.restore();
  }
  function board(k, dt) {
    var v = view[k], s = v.r / 200, x = st.special.seas[k]; if (!layer[k] || layer[k].old || layer[k].width !== tex.width) draw(k);
    g.save(); g.translate(v.x, v.y); g.scale(s, s);
    var o = NUM.filter(function (n) { return isOpen(k, n); });
    if (o.length) { g.beginPath(); o.forEach(function (n) { wedge(g, n, 15, 171, .004); }); g.fillStyle = "rgba(95,225,235,.13)"; g.fill(); }
    o.forEach(function (n) { var f = F[k][n]; if (!f.ship) return; var a = f.at ? T - f.at : 99, p = pt(n, rnd(82, 144));
      g.beginPath(); wedge(g, n, 15, 171); g.fillStyle = "rgba(255,92,30," + (.12 + .05 * Math.sin(T * 5 + n)) + ")"; g.fill(); battleship(n, a, 1);
      if (Math.random() < dt * (a < 3 ? 14 : 6) * (FX.calm ? .3 : Perf.few)) add(k, 1, function () { return {x: p[0], y: p[1], vx: rnd(1, 7), vy: rnd(-9, -2), r: rnd(3, 6.5), m: rnd(.5, 1.1), c: ["#ffb13d", "#ff6a1f", "#ffe09a"][Math.floor(rnd(0, 3))], fire: 1}; });
      if (Math.random() < dt * (a < 3 ? 7 : 2.5) * (FX.calm ? .3 : Perf.few)) add(k, 1, function () { return {x: p[0], y: p[1], vx: rnd(4, 12), vy: rnd(-15, -6), r: rnd(4, 8), m: rnd(1.5, 3), smoke: 1}; }); });
    g.drawImage(layer[k], -tex.width / 2 * 200 / R, -tex.width / 2 * 200 / R, tex.width * 200 / R, tex.width * 200 / R);
    if (st.finished) x.rest.forEach(function (n) { g.beginPath(); wedge(g, n, 16, 170); g.fillStyle = "rgba(56,189,248,.3)"; g.fill(); battleship(n, null, .95); });
    chunks.forEach(function (c) { if (c.k !== k) return; var p = c.t / c.m, z = 1 - .4 * p; g.save(); g.globalAlpha = Math.min(1, 2.2 * (1 - p)); g.translate(c.x, c.y); g.rotate(c.w * c.t); g.scale(z, z); g.translate(-c.ox, -c.oy);
      g.beginPath(); c.c.forEach(function (q, i) { if (i) g.lineTo(q[0], q[1]); else g.moveTo(q[0], q[1]); }); g.closePath(); g.save(); g.clip(); g.drawImage(tex, -tex.width / 2 * 200 / R, -tex.width / 2 * 200 / R, tex.width * 200 / R, tex.width * 200 / R); g.fillStyle = "rgba(6,50,70," + .75 * p + ")"; g.fillRect(-210, -210, 420, 420); g.restore();
      g.strokeStyle = "#8d6f43"; g.lineWidth = 1.2; g.stroke(); g.restore(); });
    g.restore();
  }
  function over(k) {                                                          // sparks, drops, darts and words, above both boards
    var v = view[k], s = v.r / 200; g.save(); g.translate(v.x, v.y); g.scale(s, s);
    parts.forEach(function (p) {
      if (p.k !== k || p.t < 0) return; var q = p.t / p.m;
      if (p.ring) { g.globalAlpha = .7 * (1 - q); g.strokeStyle = p.c; g.lineWidth = 2.2 * (1 - q) + .3; g.beginPath(); g.arc(p.x, p.y, p.r + p.ring * Math.sqrt(q), 0, 6.3); g.stroke(); return; }
      if (p.smoke) { g.globalAlpha = .42 * Math.min(1, q * 5) * (1 - q); g.fillStyle = "#2c2f33"; g.beginPath(); g.arc(p.x, p.y, p.r * (1 + 1.9 * q), 0, 6.3); g.fill(); return; }
      if (p.foam) { g.globalAlpha = .33 * (1 - q); g.fillStyle = p.c; g.beginPath(); g.arc(p.x, p.y, p.r * (1 + q), 0, 6.3); g.fill(); return; }
      if (p.flash || p.fire) { var r = p.flash ? p.r * (.6 + .6 * q) : p.r * (1 - .6 * q); g.globalCompositeOperation = "lighter"; g.globalAlpha = (p.flash ? 1 : .8) * (1 - q);
        if (r > 3) { var f = g.createRadialGradient(p.x, p.y, 0, p.x, p.y, r); f.addColorStop(0, p.c); f.addColorStop(1, "rgba(120,20,0,0)"); g.fillStyle = f; } else g.fillStyle = p.c;
        g.beginPath(); g.arc(p.x, p.y, r, 0, 6.3); g.fill(); g.globalCompositeOperation = "source-over"; return; }
      g.globalAlpha = Math.min(1, 1.8 * (1 - q)); g.fillStyle = p.c; g.beginPath(); g.arc(p.x, p.y - (p.z || 0) * .55, p.r * (1 + (p.z || 0) / 60), 0, 6.3); g.fill();
    });
    g.globalAlpha = 1;
    shells.forEach(function (b) { if (b.k !== k) return; var p = (T - b.t) / b.d, x = b.x * p, y = b.y * p, h = Math.sin(p * Math.PI); g.globalCompositeOperation = "lighter"; for (var i = 0; i < 7; i++) { var e = Math.max(0, p - i * .035); g.globalAlpha = 1 - i / 7; g.fillStyle = i ? "#ff8a2b" : "#fff6d8"; g.beginPath(); g.arc(b.x * e, b.y * e - 26 * Math.sin(e * Math.PI), (5 + 4 * h) * (1 - i / 9), 0, 6.3); g.fill(); } g.globalCompositeOperation = "source-over"; g.globalAlpha = 1; });
    darts.forEach(function (d) {
      if (d.k !== k || T < d.t) return; var a = T - d.t;
      if (a < FLY) dart(d.x, d.y, 1 - a / FLY, Math.min(1, a * 9), d.c);
      else { var b = a - FLY, w = d.wet ? b / .5 : (b - .16) / .55; if (w < 1) { g.save(); g.translate(d.x, d.y); var z = 1 - .75 * Math.max(0, w); g.scale(z, z); dart(0, 0, 0, Math.min(1, 1.5 * (1 - Math.max(0, w))), d.c); g.restore(); } }
    });
    // where this turn's darts went
    if (k === shown && T > busy - .5 && !st.special.hiding) st.turn.forEach(function (d, i) { if (d.x == null || d.label === "Miss") return; g.fillStyle = HEX[st.cur % 4]; g.strokeStyle = "#fff"; g.lineWidth = 1.4; g.beginPath(); g.arc(d.x, d.y, 6.6, 0, 6.3); g.fill(); g.stroke(); g.fillStyle = "#04121c"; g.font = '800 8.5px "Segoe UI", sans-serif'; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText(i + 1, d.x, d.y + .5); });
    texts.forEach(function (t) { if (t.k !== k) return; var z = t.t < .14 ? .5 + t.t * 4 : 1.06; g.globalAlpha = t.t > 1.3 + (t.hold || 0) ? Math.max(0, (1.8 + (t.hold || 0) - t.t) / .5) : 1; g.font = "850 " + (t.big ? 27 : 15) * z + 'px "Segoe UI", sans-serif'; g.textAlign = "center"; g.textBaseline = "middle"; g.lineJoin = "round"; g.lineWidth = t.big ? 6 : 4; g.strokeStyle = "rgba(3,12,20,.88)";
      var m = Math.max(0, Math.min(135, 205 - g.measureText(t.s).width / 2)), x = Math.max(-m, Math.min(m, t.x)), y = Math.max(-170, t.y - 16 * Math.min(1.8, t.t)); g.strokeText(t.s, x, y); g.fillStyle = t.c; g.fillText(t.s, x, y); g.globalAlpha = 1; });
    g.restore();
  }
  function words() {
    if (st.special.hiding) return;
    var P = st.players, me = (shown + P.length - 1) % P.length, wide = W > H * 1.12, S = Math.min(W, H * 1.2) / 100, v = place(P.length > 1 ? 1 - shown : 0), x = wide ? v[0] : W * .04, y = wide ? H * .09 : H - 2 * v[2] * .8;
    function line(t, yy, size, c, w, room) { g.font = (w || 650) + " " + size + 'px "Segoe UI", sans-serif'; var m = g.measureText(t).width; if (m > room) { size *= room / m; g.font = (w || 650) + " " + size + 'px "Segoe UI", sans-serif'; } g.lineJoin = "round"; g.lineWidth = size * .2; g.strokeStyle = "rgba(2,14,24,.75)"; g.strokeText(t, x, yy); g.fillStyle = c; g.fillText(t, x, yy); }
    g.textAlign = wide ? "center" : "left"; g.textBaseline = "middle"; var room = wide ? 2 * v[2] : W - 2 * v[2] - W * .1;
    line(P[me].name, y, S * 4.6, HEX[me], 800, room); line(st.finished ? "sank the whole fleet of" : "fires at", y + S * 4.4, S * 2.5, "#d5e4ee", 500, room); line(P[shown].name + (st.finished ? "" : "'s ships"), y + S * 8.8, S * 4.6, HEX[shown], 800, room);
    if (P.length > 1) { g.textAlign = "center"; x = v[0]; line(P[1 - shown].name + "'s ships", wide ? v[1] - v[2] - H * .032 : v[1] - v[2] - S * 2, S * 2.5, HEX[1 - shown], 650, 2 * v[2]); }
  }
  function frame(now) {
    raf = requestAnimationFrame(frame);
    if (!Perf.ready(now, last) || !st) return;
    var dt = Math.min(.1, (now - last) / 1000); last = now; T += dt;
    var w = box.clientWidth, h = box.clientHeight; if (!w || !h) return;
    var q = Math.min(1.5, 1250 / Math.max(w, h)) * Perf.scale, nw = Math.round(w * q), nh = Math.round(h * q), fresh = false;
    if (cv.width !== nw || cv.height !== nh) { cv.width = nw; cv.height = nh; fresh = true; } W = nw; H = nh;
    var want = Math.round(place(shown)[2]); if (fresh || !tex) { if (want < 10) return; R = want; makeBoard(); layer = []; }
    if (layer.length === F.length) { var due = todo.filter(function (e) { return T >= e.t; }); todo = todo.filter(function (e) { return T < e.t; }); due.forEach(function (e) { e.f(); }); }
    st.special.seas.forEach(function (s, k) { var a = place(k), v = view[k]; if (!v || fresh) view[k] = {x: a[0], y: a[1], r: a[2]}; else { var e = Math.min(1, dt * 4.5); v.x += (a[0] - v.x) * e; v.y += (a[1] - v.y) * e; v.r += (a[2] - v.r) * e; } });
    g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, W, H); sea.calm = FX.calm;
    var vg = g.createRadialGradient(W / 2, H / 2, H * .4, W / 2, H / 2, Math.max(W, H) * .72); vg.addColorStop(0, "rgba(0,8,16,0)"); vg.addColorStop(1, "rgba(0,10,22,.5)"); g.fillStyle = vg; g.fillRect(0, 0, W, H);
    if (shake > .02) { g.translate(rnd(-1, 1) * shake * H * .009, rnd(-1, 1) * shake * H * .009); shake *= Math.pow(.05, dt); }
    var order = view.map(function (v, k) { return k; }).sort(function (a, b) { return view[a].r - view[b].r; });
    order.forEach(function (k) { board(k, dt); }); order.forEach(over); words();
    parts = parts.filter(function (p) { p.t += dt; if (p.t < 0) return true; if (p.t > p.m) return false; var f = p.drag ? Math.pow(p.drag, dt) : 1; p.vx *= f; p.vy *= f; p.x += p.vx * dt; p.y += p.vy * dt; if (p.drop) { p.vz -= 260 * dt; p.z += p.vz * dt; if (p.z < 0) return false; } return true; });
    chunks = chunks.filter(function (c) { c.t += dt; c.x += c.vx * dt; c.y += c.vy * dt; c.vx *= Math.pow(.2, dt); c.vy *= Math.pow(.2, dt); if (c.t > c.m) { if (Math.random() < .3) wave(c.k, c.x, c.y, .25); return false; } return true; });
    shells = shells.filter(function (b) { return T - b.t < b.d; }); darts = darts.filter(function (d) { return T - d.t < FLY + 1; }); texts = texts.filter(function (t) { t.t += dt; return t.t < 1.8 + (t.hold || 0); });
  }

  // ---- hiding the ships, in secret on one screen
  function icon(on) { return '<svg class="sicon' + (on ? "" : " sunk") + '" viewBox="0 0 48 24" aria-hidden="true"><path d="M2 14h44l-6 8H9zM12 8h20v5H12zM17 3h8v5h-8zM33 9h9v2h-9z"/></svg>'; }
  function closePick() { if (pick) { pick.remove(); pick = null; } }
  function openPick(i) {
    closePick(); var s = st, need = s.special.count, mine = [], me = s.players[i].name, others = s.players.filter(function (p, j) { return j !== i; }).map(function (p) { return p.name; }).join(" and ");
    pick = document.createElement("div"); pick.className = "spick"; pick.style.setProperty("--c", HEX[i]); document.body.appendChild(pick);
    pick.innerHTML = '<div class="sdlg"><h1>' + esc(others) + ', look away!</h1><p>Only <b>' + esc(me) + '</b> may see this screen now.</p><div class="sbtn"><button type="button" class="primary" data-a="go">I am ' + esc(me) + '</button><button type="button" data-a="close">Back</button></div></div>';
    function board() {
      var m = '<rect x="-205" y="-205" width="410" height="410" fill="none"/><circle r="198" fill="#0c1118" stroke="#6e7c8a" stroke-width="1.5"/>';
      NUM.forEach(function (n, k) { var on = mine.indexOf(n) >= 0, p = pt(n, 185), c = pt(n, 112);
        m += '<g data-n="' + n + '" class="sw' + (on ? " on" : "") + '" role="button" tabindex="0" aria-pressed="' + on + '" aria-label="' + n + '"><path d="' + D.wedge(n, 16, 198) + '" fill="transparent"/><path class="sf" d="' + D.wedge(n, 16, 170) + '" fill="' + (k % 2 ? "#e6dabd" : "#1d2127") + '"/>' +
          (on ? '<image href="' + ship.toDataURL() + '" x="-46" y="-11.5" width="92" height="23" transform="translate(' + c + ") rotate(" + (k * 18 - 90) + ')"/>' : "") + '<text x="' + p[0] + '" y="' + p[1] + '" text-anchor="middle" dominant-baseline="central" font-size="18" font-weight="700" fill="' + (on ? "var(--c)" : "#eef3f8") + '">' + n + "</text></g>"; });
      pick.innerHTML = '<div class="sdlg wide"><h1>' + esc(me) + ", hide your ships</h1><p>" + (mine.length < need ? "Tap " + (need - mine.length) + (mine.length ? " more" : "") + (need - mine.length === 1 ? " number" : " numbers") : "All ships are placed. Tap one to move it.") + '</p><svg class="sboard" viewBox="-205 -205 410 410">' + m + '<circle r="16" fill="#1d8f50"/><circle r="6.4" fill="#bf352b"/></svg>' +
        '<div class="sbtn"><button type="button" class="primary" data-a="ok"' + (mine.length < need ? " disabled" : "") + '>Hide them here</button><button type="button" data-a="any">Place at random</button><button type="button" data-a="close">Back</button></div></div>';
    }
    function press(e) {
      var w = e.target.closest("[data-n]"), b = e.target.closest("[data-a]"), a = b && b.getAttribute("data-a");
      if (w) { var n = +w.getAttribute("data-n"), at = mine.indexOf(n); if (at >= 0) mine.splice(at, 1); else if (mine.length < need) mine.push(n); board(); var f = pick.querySelector('[data-n="' + n + '"]'); if (e.type === "keydown") f.focus(); }
      else if (a === "go") board();
      else if (a === "any") { mine = NUM.slice().sort(function () { return Math.random() - .5; }).slice(0, need); board(); }
      else if (a === "ok") { D.act({type: "ships", player: i, spots: mine}); closePick(); }
      else if (a === "close") closePick();
    }
    pick.onclick = press; pick.onkeydown = function (e) { e.stopPropagation(); if ((e.key === "Enter" || e.key === " ") && e.target.closest("[data-n]")) { e.preventDefault(); press(e); } if (e.key === "Escape") closePick(); };
  }
  function waiting(s) {
    var x = s.special, tv = document.body.classList.contains("tv");
    if (!x.hiding) { if (card.innerHTML) card.innerHTML = ""; card.className = ""; return; }
    var h = "<h2>Hide your ships</h2><p>Put " + (x.count === 1 ? "1 ship" : x.count + " ships") + " under the numbers of the board, without the other one seeing it.</p>" + s.players.map(function (p, i) { var r = x.seas[i].ready;
      return '<div class="srow2" style="--c:' + HEX[i] + '"><b>' + esc(p.name) + "</b>" + (r ? '<span class="ok">Ready</span>' : '<span>Not ready</span>') + (tv ? "" : '<button type="button" data-hide="' + i + '"' + (r ? "" : ' class="primary"') + ">" + (r ? "Move ships" : "Hide ships") + "</button>") + "</div>"; }).join("") +
      (s.url ? "<small>Easiest on your own phone: open <b>" + esc(s.url.replace("http://", "")) + "</b></small>" : "");
    card.className = "swait"; if (card.getAttribute("data-h") !== h || !card.innerHTML) { card.innerHTML = h; card.setAttribute("data-h", h); }
  }

  function sync(s) {                                                          // F becomes what the program says; what is not animated is simply there
    var gone = null;
    s.special.seas.forEach(function (x, k) {
      Object.keys(F[k]).forEach(function (n) { if (x.open.indexOf(+n) < 0) { if (F[k][n].ship) gone = [k, pt(+n, 112)]; delete F[k][n]; if (layer[k]) layer[k].old = true; } });          // a corrected dart: closed again
      x.open.forEach(function (n) { var is = x.sunk.indexOf(n) >= 0; if (!F[k][n]) { F[k][n] = {at: 0, ship: is}; if (layer[k]) layer[k].old = true; } else F[k][n].ship = is; });
    });
    if (gone) { texts = []; say(gone[0], gone[1][0], gone[1][1], "Seen by mistake: the ship has moved", "#a5e6ff"); texts[0].hold = 2; }       // (ships.py, corrected)
  }
  return {
    rule: "Sink the other fleet first", ownBoard: true,
    mount: function (el, s) {
      box = el; if (!ship) makeShip();
      el.innerHTML = '<canvas class="ssea"></canvas><canvas class="sscene"></canvas><div></div>';
      cv = el.querySelector(".sscene"); g = cv.getContext("2d"); card = el.lastChild; sea = Water(el.querySelector(".ssea")); sea.start();
      card.onclick = function (e) { var b = e.target.closest("[data-hide]"); if (b) openPick(+b.getAttribute("data-hide")); };
      st = s; F = s.special.seas.map(function () { return {}; }); layer = []; view = []; tex = null; todo = []; parts = []; chunks = []; darts = []; shells = []; texts = []; shake = 0; busy = 0; shown = s.special.target;
      sync(s); waiting(s);
      cancelAnimationFrame(raf); last = performance.now(); raf = requestAnimationFrame(frame);
    },
    unmount: function () { cancelAnimationFrame(raf); raf = 0; if (sea) sea.free(); st = null; closePick(); },
    update: function (s, fresh) {
      var x = s.special, t = Math.max(T + .05, busy - 1.2); st = s; waiting(s); if (!x.hiding) closePick();
      if (fresh.length && shown !== x.target) shown = x.target;
      fresh.forEach(function (i) { var d = x.darts[i]; if (d) t = shoot(x.target, d, s.turn[i], t, HEX[s.cur % 4], d.opened.filter(function (n) { return !F[x.target][n]; })); });
      sync(s);
      if (shown !== x.target) later(Math.max(T + .15, busy), function () { if (st) shown = st.special.target; });
    },
    side: function (s) {
      var x = s.special;
      return '<div class="opl n' + s.players.length + '">' + s.players.map(function (p, i) { var q = x.seas[i], L = ""; for (var k = 0; k < x.count; k++) L += icon(k < q.left);
        return '<div class="opp' + (p.active && !x.hiding ? " active" : "") + '" style="--c:' + HEX[i] + '"><div class="orow"><span class="oname">' + esc(p.name) + '</span><span class="sopen">' + (x.hiding ? (q.ready ? "ready" : "hiding ships") : q.open.length + " of 20 open") + '</span></div><div class="sfleet">' + L + "</div></div>"; }).join("") + "</div>";
    },
    slot: function (s, i) { var d = s.special.darts[i]; return !d ? "" : d.sunk.length ? '<b class="yes">' + (d.sunk.length > 1 ? d.sunk.length + " ships sunk!" : "Ship sunk!") + "</b>" : d.opened.length ? "No ship" : d.aim.length ? "Already open" : "–"; },
    sum: function (s) { var x = s.special, left = x.seas[x.target].left; return s.finished ? "" : '<div class="sum"><span>Ships left to sink</span><b class="num">' + left + "</b></div>"; },
    idle: function (s) { return s.special.hiding ? "<h2>Hide your ships</h2><div class=\"hintline big\">The first dart can be thrown when everybody is ready.</div>" : ""; }
  };
};
