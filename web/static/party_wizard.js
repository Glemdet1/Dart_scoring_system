// Wizard Duel (the rules are in dartcounter/wizard.py). One canvas with the scene, the wizards and the spells;
// the health bars and the spell list are ordinary HTML on top of it.
window.PARTY = window.PARTY || {};
window.PARTY.wizard = function (D) {
  "use strict";
  var EL = {
    fire: {c: "#ff9447", name: "Fire", at: "top", text: "Burns a rival", a: 0},
    storm: {c: "#c9a6ff", name: "Storm", at: "right", text: "All rivals, through shields", a: 90},
    ice: {c: "#7fdcff", name: "Ice", at: "bottom", text: "Halves a rival's next dart", a: 180},
    nature: {c: "#7fe08a", name: "Nature", at: "left", text: "Heals you", a: 270}
  };
  var ICON = {
    fire: '<path d="M12 2c1 4 6 6 6 12a6 6 0 0 1-12 0c0-3 2-4 2-7 2 1 3 2 3 4 1-2 2-5 1-9z"/>',
    storm: '<path d="M13 2L4 14h6l-2 8 10-13h-6l1-7z"/>',
    ice: '<path d="M12 1l5 7-5 15-5-15zM4 9l3 4-2 7-3-7zM20 9l2 4-3 7-2-7z"/>',
    nature: '<path d="M20 3C9 3 4 8 4 15c0 1 0 2 .5 3L3 21l1.6.8 1.3-2.4C14 21 21 15 20 3zM7 17c2-4 5-7 9-9-3 3-6 6-7.5 9.500z"/>'
  };
  var root, cv, g, bg = null, bgKey = "", W = 0, H = 0, K = 1, raf = 0, last = 0, time = 0, q = 1, scale = 1, size = null;
  var st = null, wiz = [], shots = [], parts = [], nums = [], bolts = [], todo = [], pending = 0, shake = 0, white = 0, lastId = null, hud = [], step = .016;
  function chance(perSecond) { return Math.random() < perSecond * step; }

  function rnd(a, b) { return a + Math.random() * (b - a); }
  function clamp(x, a, b) { return Math.max(a, Math.min(b, x)); }
  function calm() { return FX.calm; }
  var mixed = {};
  function mix(a, b, t) {                  // "#rrggbb" colours
    var key = a + b + t; if (mixed[key]) return mixed[key];
    var x = parseInt(a.slice(1), 16), y = parseInt(b.slice(1), 16), o = "#";
    [16, 8, 0].forEach(function (s) { var v = Math.round((x >> s & 255) * (1 - t) + (y >> s & 255) * t); o += (v < 16 ? "0" : "") + v.toString(16); });
    return mixed[key] = o;
  }
  var glows = {};
  function glow(x, y, r, c, a) {           // a soft ball of light (from a small ready-made picture: fast)
    if (r <= 0 || a <= 0) return;
    var s = glows[c];
    if (!s) {
      s = glows[c] = document.createElement("canvas"); s.width = s.height = 64;
      var k = s.getContext("2d"), v = parseInt(c.slice(1), 16), rgb = (v >> 16) + "," + (v >> 8 & 255) + "," + (v & 255), d = k.createRadialGradient(32, 32, 0, 32, 32, 32);
      d.addColorStop(0, "rgba(" + rgb + ",1)"); d.addColorStop(.25, "rgba(" + rgb + ",.62)"); d.addColorStop(.6, "rgba(" + rgb + ",.16)"); d.addColorStop(1, "rgba(" + rgb + ",0)");
      k.fillStyle = d; k.fillRect(0, 0, 64, 64);
    }
    g.globalAlpha = Math.min(1, a); g.drawImage(s, x - r, y - r, 2 * r, 2 * r);
  }

  // ---------- the scene (drawn once) ----------
  function ridge(k, base, amp, seed, c1, c2) {
    var x, y = function (x) { var u = x / W * 6.28; return base - amp * (.5 + .32 * Math.sin(u * 1.3 + seed) + .2 * Math.sin(u * 3.1 + seed * 2.3) + .1 * Math.sin(u * 7.7 + seed * 5) + .045 * Math.sin(u * 19 + seed)); };
    k.beginPath(); k.moveTo(0, H);
    for (x = 0; x <= W; x += 3) k.lineTo(x, y(x));
    k.lineTo(W, H); k.closePath();
    var f = k.createLinearGradient(0, base - amp, 0, base + amp); f.addColorStop(0, c1); f.addColorStop(1, c2); k.fillStyle = f; k.fill();
    return y;
  }
  function seeded(n) { return function () { n = (n * 16807) % 2147483647; return n / 2147483647; }; }
  function backdrop(blood) {
    var c = document.createElement("canvas"); c.width = cv.width; c.height = cv.height;
    var k = c.getContext("2d"), r = seeded(77), i, f; k.scale(K, K);
    var sky = blood ? ["#12040f", "#3a0d1f", "#7c2430", "#b4503c"] : ["#070a20", "#141a48", "#34336f", "#76568c"];
    f = k.createLinearGradient(0, 0, 0, H * .72); sky.forEach(function (s, j) { f.addColorStop([0, .42, .78, 1][j], s); }); k.fillStyle = f; k.fillRect(0, 0, W, H);
    for (i = 0; i < 190; i++) { var m = r(); k.globalAlpha = .25 + .75 * r(); k.fillStyle = m > .85 ? "#ffe9c4" : "#e8edff"; k.beginPath(); k.arc(r() * W, r() * H * .55, (m > .93 ? 1.7 : .8) * H / 800 + .2, 0, 6.3); k.fill(); }
    k.globalAlpha = 1;
    // moon
    var mx = W * .5, my = H * .27, mr = H * .105, mc = blood ? ["#ffc3a0", "#e2553c", "#a02a25"] : ["#fffdf2", "#eee6cf", "#c5bba6"];
    f = k.createRadialGradient(mx, my, mr * .7, mx, my, mr * 4.4); f.addColorStop(0, blood ? "rgba(255,90,60,.5)" : "rgba(205,215,255,.42)"); f.addColorStop(1, "rgba(120,120,255,0)");
    k.fillStyle = f; k.fillRect(0, 0, W, H);
    f = k.createRadialGradient(mx - mr * .35, my - mr * .35, 0, mx, my, mr * 1.15); f.addColorStop(0, mc[0]); f.addColorStop(.65, mc[1]); f.addColorStop(1, mc[2]);
    k.fillStyle = f; k.beginPath(); k.arc(mx, my, mr, 0, 6.3); k.fill();
    k.fillStyle = mc[2]; [[-.3, -.2, .2], [.25, .1, .27], [-.1, .45, .14], [.4, -.4, .11], [-.55, .2, .1]].forEach(function (z) { k.globalAlpha = .38; k.beginPath(); k.arc(mx + z[0] * mr, my + z[1] * mr, z[2] * mr, 0, 6.3); k.fill(); });
    k.globalAlpha = 1;
    // clouds across the moon
    [[.36, .335, .2], [.66, .24, .17], [.13, .2, .16], [.88, .37, .19]].forEach(function (z) {
      for (var j = 0; j < 9; j++) { var cx = (z[0] + (r() - .5) * z[2] * 1.6) * W, cy = (z[1] + (r() - .5) * .025) * H, cr = z[2] * W * (.2 + .25 * r());
        f = k.createRadialGradient(cx, cy, 0, cx, cy, cr); f.addColorStop(0, blood ? "rgba(70,16,30,.36)" : "rgba(60,62,120,.36)"); f.addColorStop(1, "rgba(40,40,90,0)");
        k.save(); k.translate(0, cy * .72); k.scale(1, .28); k.fillStyle = f; k.beginPath(); k.arc(cx, cy, cr, 0, 6.3); k.fill(); k.restore(); }
    });
    ridge(k, H * .62, H * .2, 1.2, blood ? "#6d2a3a" : "#4d4682", blood ? "#8d3b3c" : "#6d5890");
    ridge(k, H * .68, H * .17, 4.1, blood ? "#43172b" : "#2c2c62", blood ? "#5d2431" : "#443f78");
    // the castle
    var bx = W * .5, by = H * .645, u = H * .0105, dark = blood ? "#230b19" : "#161740";
    k.fillStyle = dark;
    [[-13, 13, 4], [-8, 19, 3], [-3, 15, 6], [3.5, 25, 4], [9, 17, 3.4], [13, 11, 4]].forEach(function (t) {
      k.fillRect(bx + (t[0] - t[2] / 2) * u, by - t[1] * u, t[2] * u, (t[1] + 14) * u);
      k.beginPath(); k.moveTo(bx + (t[0] - t[2] * .75) * u, by - t[1] * u); k.lineTo(bx + t[0] * u, by - (t[1] + t[2] * 1.9) * u); k.lineTo(bx + (t[0] + t[2] * .75) * u, by - t[1] * u); k.fill();
    });
    k.fillRect(bx - 15 * u, by - 6 * u, 30 * u, 20 * u);
    k.fillStyle = "#ffcf7a"; [[-13, 9], [-8, 14], [-3, 10], [-3, 5], [3.5, 20], [3.5, 13], [3.5, 7], [9, 12], [13, 7]].forEach(function (t) { k.globalAlpha = .55 + .45 * r(); k.fillRect(bx + (t[0] - .35) * u, by - t[1] * u, .8 * u, 1.5 * u); });
    k.globalAlpha = 1;
    // pines
    var y = ridge(k, H * .775, H * .11, 2.6, blood ? "#210a17" : "#10143a", blood ? "#16060f" : "#090c24");
    k.fillStyle = blood ? "#1d0914" : "#0e1233";
    for (i = 0; i < 80; i++) { var tx = r() * W, ty = y(tx) + 4, th = H * (.035 + .045 * r());
      for (var l = 0; l < 4; l++) { var yy = ty - th * l * .24, hw = th * (.24 - l * .045); k.beginPath(); k.moveTo(tx - hw, yy); k.lineTo(tx, yy - th * .4); k.lineTo(tx + hw, yy); k.fill(); } }
    // the stone towers the wizards stand on
    wiz.forEach(function (w) {
      var tw = w.h * .43, top = w.y, rr = seeded(Math.round(w.x) + 11);
      f = k.createLinearGradient(w.x - tw, 0, w.x + tw, 0); f.addColorStop(0, "#1b1e33"); f.addColorStop(.35, "#5a5f7e"); f.addColorStop(.62, "#414562"); f.addColorStop(1, "#14162a");
      k.fillStyle = f; k.beginPath(); k.moveTo(w.x - tw * .86, top); k.lineTo(w.x - tw * .8, H); k.lineTo(w.x + tw * .8, H); k.lineTo(w.x + tw * .86, top); k.fill();
      var bh = w.h * .085;
      for (var row = 0, yy2 = top + bh * 1.3; yy2 < H; row++, yy2 += bh) {
        k.strokeStyle = "rgba(8,9,22,.6)"; k.lineWidth = Math.max(1, bh * .09); k.beginPath(); k.moveTo(w.x - tw * .85, yy2); k.quadraticCurveTo(w.x, yy2 + bh * .22, w.x + tw * .85, yy2); k.stroke();
        for (var b = -3; b <= 3; b++) { var bxx = w.x + (b + (row % 2) * .5) * tw * .27; if (Math.abs(bxx - w.x) > tw * .8) continue;
          k.beginPath(); k.moveTo(bxx, yy2 + bh * .12); k.lineTo(bxx, yy2 + bh * 1.05); k.stroke();
          if (rr() > .72) { k.fillStyle = rr() > .5 ? "rgba(255,255,255,.055)" : "rgba(0,0,0,.16)"; k.fillRect(bxx, yy2 + bh * .1, tw * .25, bh * .9); } }
      }
      f = k.createLinearGradient(w.x - tw, 0, w.x + tw, 0); f.addColorStop(0, "#2a2e49"); f.addColorStop(.4, "#8288a8"); f.addColorStop(1, "#242743");
      k.fillStyle = f; k.beginPath(); k.ellipse(w.x, top + bh * .85, tw, bh * 1.05, 0, 0, 3.15); k.lineTo(w.x - tw, top); k.ellipse(w.x, top, tw, bh * 1.05, 0, 3.14, 6.29); k.lineTo(w.x + tw, top + bh * .85); k.fill();
      k.fillStyle = "#6a7093"; k.beginPath(); k.ellipse(w.x, top, tw, bh * 1.05, 0, 0, 6.3); k.fill();
      k.strokeStyle = w.c; k.globalAlpha = .75; k.lineWidth = Math.max(1.2, bh * .13); k.beginPath(); k.ellipse(w.x, top, tw * .78, bh * .78, 0, 0, 6.3); k.stroke();
      k.globalAlpha = .4; k.beginPath(); k.ellipse(w.x, top, tw * .6, bh * .58, 0, 0, 6.3); k.stroke(); k.globalAlpha = 1;
    });
    return c;
  }

  function layout() {
    var w = root.clientWidth, h = root.clientHeight, k = Math.min(window.devicePixelRatio || 1, 1500 / w, 2) * Perf.scale; if (!w || !h || w === W && h === H && cv.width === Math.round(w * k)) return;
    W = w; H = h; K = k; scale = Perf.scale; cv.width = Math.round(W * K); cv.height = Math.round(H * K);
    var n = wiz.length, tall = root.querySelector(".wz-spells").offsetHeight / H;
    var X = n === 2 ? [.2, .8] : n === 3 ? [.17, .5, .83] : [.135, .38, .62, .865], floor = 1 - tall - .045;
    wiz.forEach(function (z, i) {
      z.h = Math.min(H * (n === 2 ? .37 : .3), W * (n === 2 ? .36 : n === 3 ? .27 : .215));
      z.x = W * X[i]; z.y = H * (floor - (n === 3 && i === 1 ? .07 : n === 4 && (i === 1 || i === 2) ? .075 : 0));
      z.f = X[i] < .5 || (X[i] === .5) ? 1 : -1;
      var el = hud[i]; el.style.left = clamp(z.x, 0, W) + "px"; el.style.top = z.y - z.h * 1.13 + "px"; el.style.width = W * (n === 2 ? .3 : n === 3 ? .27 : .215) + "px";
    });
    bgKey = "";
  }
  function orb(w) { var a = w.f * .5 * w.cast, hx = w.x + w.f * w.h * .25, hy = w.y - w.h * .5, l = w.h * .43; return [hx + Math.sin(a) * l + w.f * w.h * .03, hy - Math.cos(a) * l - w.bob]; }
  function chest(w) { return [w.x, w.y - w.h * .5]; }

  // ---------- a wizard (100 units tall, feet at 0,0, facing right) ----------
  function drawWizard(w, i) {
    var u = w.h / 100, t = time + i * 1.7, k, c = w.c, d = mix(c, "#05060f", .72), m = mix(c, "#0a0b1c", .38), l = mix(c, "#ffffff", .22);
    if (w.outT) return drawAsh(w, u, d, m);
    var hit = Math.max(0, 1 - (time - w.hitT) / .45), sx = hit && !calm() ? Math.sin(time * 70) * 3.2 * hit : 0, lean = w.f * (w.cast * .07 - hit * .1);
    w.bob = w.frozen ? 0 : Math.sin(t * 2) * w.h * .006 + (w.won ? Math.abs(Math.sin(time * 5)) * w.h * .035 : 0);
    var sway = w.frozen ? 0 : Math.sin(t * 1.6) * 2;
    g.globalAlpha = .45; g.fillStyle = "#05060f"; g.beginPath(); g.ellipse(w.x, w.y, 27 * u, 4.5 * u, 0, 0, 6.3); g.fill(); g.globalAlpha = 1;
    g.save(); g.translate(w.x, w.y - w.bob); g.rotate(lean); g.scale(u * w.f, u); g.translate(sx, 0);
    // robe
    var f = g.createLinearGradient(-26, 0, 28, 0); f.addColorStop(0, d); f.addColorStop(.4, m); f.addColorStop(.66, w.dark ? m : mix(m, l, .55)); f.addColorStop(1, d);
    g.fillStyle = f; g.beginPath(); g.moveTo(-11, -61); g.bezierCurveTo(-17, -42, -19 + sway * .4, -20, -26 + sway, -1); g.quadraticCurveTo(-13 + sway, 5, 0, 2.5); g.quadraticCurveTo(14 + sway, 5, 25 + sway, -1); g.bezierCurveTo(18, -22, 15, -42, 11, -61); g.closePath(); g.fill();
    g.strokeStyle = "rgba(3,4,14,.34)"; g.lineWidth = 1.5; [[-5, -14], [2, 2], [8, 14]].forEach(function (z) { g.beginPath(); g.moveTo(z[0], -34); g.quadraticCurveTo(z[0] * 1.2, -16, z[1] + sway, 1); g.stroke(); });
    g.strokeStyle = w.dark ? "#a33a4a" : "#f0cd77"; g.lineWidth = 2; g.beginPath(); g.moveTo(-25 + sway, -3.5); g.quadraticCurveTo(-13 + sway, 2.3, 0, 0); g.quadraticCurveTo(14 + sway, 2.3, 24 + sway, -3.5); g.stroke();
    g.fillStyle = w.dark ? "#3a1420" : "#6b4a22"; g.beginPath(); g.moveTo(-15.5, -39); g.quadraticCurveTo(0, -34, 14.5, -39); g.lineTo(15, -35); g.quadraticCurveTo(0, -30, -16.5, -35); g.fill();
    g.fillStyle = "#f0cd77"; g.fillRect(-2.4, -37.6, 5.2, 5.2);
    // the arm at the back
    g.fillStyle = d; g.beginPath(); g.moveTo(-10, -57); g.quadraticCurveTo(-22, -48, -21, -33); g.lineTo(-12, -32); g.quadraticCurveTo(-9, -42, -6, -50); g.fill();
    g.fillStyle = w.dark ? "#93a084" : "#e5b18f"; g.beginPath(); g.arc(-16.5, -31.5, 3, 0, 6.3); g.fill();
    // staff and front arm
    g.save(); g.translate(25, -50); g.rotate(.5 * w.cast); var up = w.cast * 4; g.translate(0, -up);
    g.strokeStyle = w.dark ? "#37303c" : "#7a5230"; g.lineCap = "round"; g.lineWidth = 2.9; g.beginPath(); g.moveTo(-1, 49); g.quadraticCurveTo(1.5, 10, 0, -31); g.stroke();
    g.strokeStyle = w.dark ? "#5a4c60" : "#a87848"; g.lineWidth = 1; g.beginPath(); g.moveTo(-1.6, 40); g.quadraticCurveTo(.8, 10, -.7, -28); g.stroke();
    g.strokeStyle = w.dark ? "#37303c" : "#7a5230"; g.lineWidth = 2.3; g.beginPath(); g.moveTo(0, -31); g.bezierCurveTo(-8, -38, -5, -49, 3, -50); g.moveTo(0, -31); g.bezierCurveTo(7, -34, 10, -41, 7, -45); g.stroke();
    k = w.castC || (w.dark ? "#ff5a5a" : l); g.globalCompositeOperation = "lighter"; glow(2, -41, 11 + 13 * w.cast + Math.sin(t * 3) * 1.3, k, .75); g.globalCompositeOperation = "source-over"; g.globalAlpha = 1;
    g.fillStyle = mix(k, "#ffffff", .55); g.beginPath(); g.arc(2, -41, 4.3, 0, 6.3); g.fill();
    g.restore();
    var hx = 25, hy = -50 - w.cast * 4;
    f = g.createLinearGradient(5, -60, 24, -40); f.addColorStop(0, m); f.addColorStop(1, w.dark ? m : mix(m, l, .45)); g.fillStyle = f;
    g.beginPath(); g.moveTo(5, -60); g.quadraticCurveTo(16, -60, hx - 1, hy - 4); g.lineTo(hx - 1, hy + 11); g.quadraticCurveTo(13, -40, 5, -46); g.fill();
    g.fillStyle = "rgba(3,4,14,.42)"; g.beginPath(); g.ellipse(hx - 1, hy + 3.5, 2.1, 7.3, 0, 0, 6.3); g.fill();
    g.fillStyle = w.dark ? "#93a084" : "#f0c09c"; g.beginPath(); g.arc(hx + .5, hy, 3.4, 0, 6.3); g.fill();
    if (w.dark) {                          // the computer wizard: a hood, horns and red eyes
      f = g.createLinearGradient(-13, -90, 13, -58); f.addColorStop(0, "#4b1a33"); f.addColorStop(1, "#1a0815"); g.fillStyle = f;
      g.beginPath(); g.moveTo(-14, -54); g.bezierCurveTo(-18, -80, -8, -93, 3, -91); g.bezierCurveTo(14, -88, 16, -72, 12, -54); g.quadraticCurveTo(0, -49, -14, -54); g.fill();
      g.fillStyle = "#d9cbb8"; [[-9, -86, -19, -96, -15, -107, -1], [8, -87, 17, -95, 15, -107, 1]].forEach(function (z) { g.beginPath(); g.moveTo(z[0], z[1]); g.quadraticCurveTo(z[2], z[3], z[4], z[5]); g.quadraticCurveTo(z[2] - 5 * z[6], z[3] + 3, z[0] - 5 * z[6], z[1] - 2); g.fill(); });
      g.fillStyle = "#070309"; g.beginPath(); g.ellipse(2.5, -69, 9, 12, .05, 0, 6.3); g.fill();
      g.globalCompositeOperation = "lighter"; [-1.5, 6.5].forEach(function (x) { glow(x, -70, 6, "#ff3b30", .9); }); g.globalCompositeOperation = "source-over"; g.globalAlpha = 1;
      g.fillStyle = "#ffd9c9"; [-1.5, 6.5].forEach(function (x) { g.beginPath(); g.ellipse(x, -70, 1.9, 1, x > 3 ? -.35 : .35, 0, 6.3); g.fill(); });
    } else {
      g.fillStyle = "#e9b592"; g.beginPath(); g.ellipse(1, -68, 9.3, 9.6, 0, 0, 6.3); g.fill();
      g.fillStyle = "#f6cdab"; g.beginPath(); g.ellipse(3.5, -68, 6.6, 8, 0, 0, 6.3); g.fill();
      // beard
      f = g.createLinearGradient(-8, -66, 10, -34); f.addColorStop(0, "#ffffff"); f.addColorStop(1, "#b7bed6"); g.fillStyle = f;
      g.beginPath(); g.moveTo(-8.5, -70); g.bezierCurveTo(-12, -56, -7, -42, 2 + sway * .5, -32); g.bezierCurveTo(9, -42, 13, -55, 10, -69); g.quadraticCurveTo(8, -62, 2, -62.5); g.quadraticCurveTo(-4, -61, -8.5, -70); g.fill();
      g.strokeStyle = "rgba(110,120,160,.5)"; g.lineWidth = .8; [[-4, -56, -1], [2, -56, 2], [7, -56, 4]].forEach(function (z) { g.beginPath(); g.moveTo(z[0], z[1]); g.quadraticCurveTo(z[0], -46, z[2] + sway * .5, -37); g.stroke(); });
      g.fillStyle = "#fff"; g.beginPath(); g.ellipse(-.5, -62.8, 4.6, 1.9, -.25, 0, 6.3); g.ellipse(6.5, -62.8, 4.3, 1.8, .3, 0, 6.3); g.fill();
      g.fillStyle = "#e39f7d"; g.beginPath(); g.ellipse(4.8, -66.3, 2.5, 2.2, 0, 0, 6.3); g.fill();
      var blink = !w.frozen && (t % 4.3) < .12; g.fillStyle = "#1b2140"; [[.5], [8]].forEach(function (z) { g.beginPath(); g.ellipse(z[0], -70, 1.25, blink ? .2 : 1.7, 0, 0, 6.3); g.fill(); });
      g.strokeStyle = "#f4f5fb"; g.lineWidth = 1.9; g.beginPath(); g.moveTo(-2.5, -73.6); g.lineTo(2.5, -72.8 + w.cast); g.moveTo(6.4, -72.8 + w.cast); g.lineTo(10, -73.8); g.stroke();
      // hat
      var tip = Math.sin(t * 1.3) * 2.5;
      f = g.createLinearGradient(-13, 0, 15, 0); f.addColorStop(0, d); f.addColorStop(.6, mix(m, l, .35)); f.addColorStop(1, m); g.fillStyle = f;
      g.beginPath(); g.moveTo(-10.5, -76); g.bezierCurveTo(-8, -88, -8, -97, -15 + tip, -104); g.quadraticCurveTo(-4 + tip, -107, 1, -99); g.bezierCurveTo(6, -92, 9, -86, 12, -76); g.closePath(); g.fill();
      g.fillStyle = m; g.beginPath(); g.ellipse(1, -75.5, 20, 4.4, .03, 0, 6.3); g.fill(); g.fillStyle = mix(m, l, .5); g.beginPath(); g.ellipse(2, -76.3, 17.5, 3, .03, 0, 6.3); g.fill();
      g.fillStyle = f; g.beginPath(); g.moveTo(-10.5, -77); g.quadraticCurveTo(1, -73.5, 12, -77); g.lineTo(10.6, -81.5); g.quadraticCurveTo(1, -78, -9.7, -81.5); g.fill();
      g.fillStyle = "#f0cd77"; g.beginPath(); g.moveTo(-10.5, -77); g.quadraticCurveTo(1, -73.5, 12, -77); g.lineTo(11, -80.2); g.quadraticCurveTo(1, -76.7, -9.9, -80.2); g.fill();
      star(3, -88, 3.4, "#ffe9a8"); star(-4, -95, 1.9, "#ffe9a8");
    }
    if (hit > 0) { g.globalCompositeOperation = "lighter"; glow(0, -48, 52, w.hitC || "#ffffff", hit * .75); g.globalCompositeOperation = "source-over"; g.globalAlpha = 1; }
    if (w.frozen) drawIce();
    g.restore();
    if (w.burn) {            // burning: flames up the robe
      if (chance(45 * q)) parts.push({k: "flame", x: w.x + rnd(-17, 17) * u, y: w.y - rnd(2, 40) * u, vx: rnd(-6, 6) * u, vy: -rnd(24, 48) * u, r: rnd(4.5, 9) * u, life: 0, max: rnd(.35, .75), c: Math.random() < .5 ? "#ff7a2c" : "#ffc04d"});
      g.globalCompositeOperation = "lighter"; glow(w.x, w.y - 18 * u, 34 * u, "#ff6a1f", .28 + .1 * Math.sin(time * 17)); g.globalCompositeOperation = "source-over"; g.globalAlpha = 1;
    }
    if (w.shield > 0) bubble(w, u);
  }
  function star(x, y, r, c) { g.fillStyle = c; g.beginPath(); for (var a = 0; a < 10; a++) { var q1 = a * Math.PI / 5 - 1.57, rr = a % 2 ? r * .42 : r; g.lineTo(x + Math.cos(q1) * rr, y + Math.sin(q1) * rr); } g.fill(); }
  function drawIce() {                     // a frozen wizard stands in a block of ice
    var P = [[-24, 2], [-30, -26], [-22, -58], [-14, -84], [4, -96], [20, -86], [33, -60], [32, -22], [27, 2]];
    var f = g.createLinearGradient(-28, -90, 30, 0); f.addColorStop(0, "rgba(225,250,255,.62)"); f.addColorStop(.5, "rgba(120,210,250,.4)"); f.addColorStop(1, "rgba(70,150,225,.6)");
    g.fillStyle = f; g.strokeStyle = "rgba(235,252,255,.9)"; g.lineWidth = 1.2; g.lineJoin = "round";
    g.beginPath(); P.forEach(function (p) { g.lineTo(p[0], p[1]); }); g.closePath(); g.fill(); g.stroke();
    g.strokeStyle = "rgba(255,255,255,.5)"; g.lineWidth = .8; [[-14, -84, -8, -40], [-8, -40, -24, 2], [-8, -40, 14, -52], [14, -52, 20, -86], [14, -52, 27, 2], [14, -52, 33, -60]].forEach(function (z) { g.beginPath(); g.moveTo(z[0], z[1]); g.lineTo(z[2], z[3]); g.stroke(); });
    g.fillStyle = "rgba(255,255,255,.35)"; g.beginPath(); g.moveTo(-19, -56); g.lineTo(-12, -78); g.lineTo(-9, -74); g.lineTo(-15, -48); g.fill();
    g.fillStyle = "rgba(210,244,255,.92)"; for (var i = 0; i < 6; i++) { var x = -23 + i * 9.5; g.beginPath(); g.moveTo(x - 4.5, 3); g.lineTo(x, 3 + 7 + (i * 5) % 7); g.lineTo(x + 4.5, 3); g.fill(); }
  }
  function bubble(w, u) {
    var x = w.x + w.f * 2 * u, y = w.y - 49 * u, r = 58 * u, p = Math.max(0, 1 - (time - w.shT) / .5), a = .25 + .5 * w.shield / 60, f;
    f = g.createRadialGradient(x - r * .3, y - r * .4, r * .2, x, y, r); f.addColorStop(0, "rgba(150,205,255,0)"); f.addColorStop(.72, "rgba(120,190,255," + .1 * (a + p) + ")"); f.addColorStop(1, "rgba(170,220,255," + Math.min(.9, .5 * a + p * .6) + ")");
    g.fillStyle = f; g.beginPath(); g.arc(x, y, r * (1 + .1 * p), 0, 6.3); g.fill();
    g.strokeStyle = "rgba(205,235,255," + Math.min(1, .35 + a * .5 + p) + ")"; g.lineWidth = u * (1 + 2 * p); g.stroke();
    g.lineWidth = u * 2.2; g.strokeStyle = "rgba(255,255,255,.5)"; g.beginPath(); g.arc(x, y, r * .88, 3.6 + Math.sin(time) * .1, 4.4 + Math.sin(time) * .1); g.stroke();
  }
  function drawAsh(w, u, d, m) {           // out of the duel: only the hat and the staff are left, smoking
    var p = clamp((time - w.outT) / .7, 0, 1); g.save(); g.translate(w.x, w.y); g.scale(u * w.f, u);
    g.fillStyle = "#15141f"; g.beginPath(); g.moveTo(-26 * p, 2); g.quadraticCurveTo(-12, -11 * p, 0, -10 * p); g.quadraticCurveTo(13, -9 * p, 25 * p, 2); g.fill();
    g.fillStyle = "#2d2b3a"; g.beginPath(); g.moveTo(-17 * p, 1); g.quadraticCurveTo(-5, -8 * p, 4, -6 * p); g.quadraticCurveTo(10, -3, 13 * p, 1); g.fill();
    g.strokeStyle = "#7a5230"; g.lineCap = "round"; g.lineWidth = 2.6; g.beginPath(); g.moveTo(8, 1); g.lineTo(34, -3); g.moveTo(-31, 0); g.lineTo(-17, -4); g.stroke();
    g.save(); g.translate(-2, -9 - (1 - p) * 60); g.rotate(-.28 * p); g.scale(.95, .95);
    if (w.dark) { g.fillStyle = "#3a1428"; g.beginPath(); g.moveTo(-15, 3); g.quadraticCurveTo(-9, -15, 3, -14); g.quadraticCurveTo(13, -10, 15, 3); g.fill(); g.fillStyle = "#d9cbb8"; g.beginPath(); g.moveTo(-6, -12); g.quadraticCurveTo(-15, -19, -11, -28); g.quadraticCurveTo(-9, -18, -1, -13); g.fill(); }
    else { g.fillStyle = m; g.beginPath(); g.moveTo(-11, 0); g.bezierCurveTo(-8, -12, -9, -20, -17, -25); g.quadraticCurveTo(-2, -30, 4, -18); g.lineTo(12, 0); g.fill(); g.fillStyle = "#f0cd77"; g.fillRect(-10.5, -5, 21.5, 3); g.fillStyle = d; g.beginPath(); g.ellipse(1, 0, 20, 4, 0, 0, 6.3); g.fill(); }
    g.restore(); g.restore(); g.globalAlpha = 1;
    if (chance(7 * q)) parts.push({k: "smoke", x: w.x + rnd(-10, 10) * u, y: w.y - 8 * u, vx: rnd(-3, 5) * u, vy: -rnd(9, 16) * u, r: rnd(5, 9) * u, life: 0, max: rnd(1.5, 2.6), c: "#8d90a8"});
  }

  // ---------- spells ----------
  function burst(x, y, n, sp, cs, o) {
    o = o || {}; n = Math.ceil(n * q * (calm() ? .35 : 1)); var u = H / 100;
    for (var i = 0; i < n && parts.length < 800; i++) { var a = rnd(0, 6.283), v = sp * u * Math.sqrt(Math.random());
      parts.push({k: o.k || "spark", x: x, y: y, vx: Math.cos(a) * v, vy: Math.sin(a) * v - (o.up || 0) * u, r: rnd(.3, o.size || .9) * u, life: 0, max: rnd(.35, o.life || .9), c: cs[i % cs.length], grav: (o.grav == null ? 45 : o.grav) * u, a: rnd(0, 6.3), w: rnd(-7, 7)}); }
  }
  function number(x, y, t, c, big) { nums.push({x: x + rnd(-1, 1) * W * .015, y: y, t: t, c: c, r: H * (.045 + .028 * (big || 0)), life: 0}); }
  function later(sec, f) { pending++; todo.push({at: time + sec, f: f}); }
  function quake(k) { if (!calm()) shake = Math.max(shake, k); }

  function impact(c, h) {                  // the spell reaches wizard h.to
    var w = wiz[h.to], p = chest(w), big = c.power;
    w.hitT = time; w.hitC = EL[c.el] ? EL[c.el].c : "#d8ffb0";
    if (c.el === "fire") { burst(p[0], p[1], 40 + 45 * big, 28 + 16 * big, ["#ffd76a", "#ff8a35", "#ff4d23", "#fff3c9"], {size: 1.2, life: 1.1}); burst(p[0], p[1], 10 * big, 16, ["#4a4250"], {k: "smoke", size: 4, life: 1.6, grav: -14}); }
    if (c.el === "ice") { burst(p[0], p[1], 26 + 30 * big, 30 + 12 * big, ["#e9fbff", "#8fdcff", "#ffffff"], {k: "shard", size: 1.6, life: 1.1, grav: 70}); burst(p[0], p[1], 8 * big, 12, ["#cfeeff"], {k: "smoke", size: 4, life: 1.2, grav: 6}); }
    if (c.el === "storm") burst(p[0], p[1], 30 + 26 * big, 42, ["#ffffff", "#d8c2ff", "#9c78ff"], {size: .8, life: .6});
    if (c.el === "comet") { burst(p[0], p[1], 130, 62, ["#ffffff", "#c8ffb0", "#ffe27a", "#6fe07a"], {size: 1.5, life: 1.5}); white = calm() ? 0 : .45; }
    if (h.block) { w.shT = time; w.shield = Math.max(0, w.shield - h.block); number(p[0], p[1] - w.h * .28, "Blocked " + h.block, "#a9dcff", 0); }
    if (h.dmg) { w.hp = Math.max(0, w.hp - h.dmg); number(p[0], p[1] - w.h * (h.block ? .08 : .2), "−" + h.dmg, "#ffffff", big / 3); }
    if (c.ko.indexOf(h.to) >= 0) { w.outT = time; w.hp = w.shield = 0; w.burn = 0; w.frozen = false; burst(p[0], p[1], 170, 60, [w.c, "#ffffff", "#3a3548", "#ffb347"], {size: 1.6, life: 1.8}); burst(p[0], p[1], 26, 22, ["#5c586b"], {k: "smoke", size: 6, life: 2.4, grav: -10}); quake(1.8); }
    else if (h.dmg || h.block) { if (c.el === "fire") w.burn = 1; if (c.el === "ice") w.frozen = true; }
    quake([.0, .35, .7, 1.2][big]); bars();
  }
  function cast(from, c, wait) {           // wizard `from` casts what one dart did
    later(wait, function () {
      var w = wiz[from], col = c.el === "comet" ? "#d8ffb0" : c.el === "miss" ? "#9aa3b8" : EL[c.el].c; if (!w || w.outT && !c.hits.length) return;
      if (w.frozen) { w.frozen = false; burst(w.x, w.y - w.h * .5, 70, 34, ["#e9fbff", "#8fdcff", "#ffffff"], {k: "shard", size: 2.2, life: 1.2, grav: 80}); bars(); }
      w.castT = time; w.castC = col; var o = orb(w), u = w.h / 100, big = c.power;
      if (c.el === "miss") { burst(o[0], o[1], 9, 7, ["#8d93a8", "#6b7188"], {k: "smoke", size: 2.5, life: 1.1, grav: -8}); number(o[0], o[1] - H * .03, "Miss", "#c3cbe0", 0); return; }
      burst(o[0], o[1], 14, 14, [col, "#ffffff"], {size: .7, life: .5, grav: 0});
      if (c.half) number(w.x, w.y - w.h * .18, "Half power", "#9be9ff", 0);
      if (c.shield) { w.shield = Math.min(60, w.shield + c.shield); w.shT = time; number(w.x, w.y - w.h * .72, "+" + c.shield + " shield", "#a9dcff", 0); }
      if (c.el === "nature") Sound.play("wiz_heal"); else if (c.el === "fire") Sound.play("wiz_fire");
      if (c.el === "nature") {
        for (var i = 0; i < (20 + 16 * big) * (calm() ? .4 : q); i++) parts.push({k: "leaf", orb: w, a: rnd(0, 6.3), w: rnd(2.5, 5), rad: rnd(16, 34) * u, y0: rnd(-4, 26), y: 0, x: 0, r: rnd(2.2, 4) * u, life: -rnd(0, .5), max: rnd(1, 1.6), c: ["#7fe08a", "#b6f29a", "#3fae62", "#ffe9a8"][i % 4]});
        if (c.heal) { w.hp = Math.min(st.hpmax, w.hp + c.heal); number(w.x, w.y - w.h * .42, "+" + c.heal, "#8ff0a0", big / 3); }
        bars(); return;
      }
      bars();
      c.hits.forEach(function (h, j) {
        var to = chest(wiz[h.to]), d = c.el === "storm" ? .5 : c.el === "comet" ? .95 : c.el === "ice" ? .42 : .6;
        shots.push({el: c.el, x0: c.el === "comet" ? to[0] - W * .42 : o[0], y0: c.el === "comet" ? -H * .2 : o[1], x1: to[0], y1: to[1], t0: time + j * .08, d: d, big: big, s: Math.random() * 9});
        later(d + j * .08, function () { if (!j && c.el !== "fire") Sound.play("wiz_" + c.el); if (c.el === "storm") strike(wiz[h.to], big); impact(c, h); });
      });
    });
  }
  function strike(w, big) {
    var n = 1 + (big > 1 ? 1 : 0) + (big > 2 ? 1 : 0);
    for (var b = 0; b < n; b++) { var p = chest(w), x = p[0] + rnd(-.09, .09) * W, y = H * .06, pts = [[x, y]], side = [];
      while (y < p[1]) { y += rnd(.02, .055) * H; var k = clamp((y - H * .06) / (p[1] - H * .06), 0, 1); x += (p[0] - x) * k * .5 + rnd(-.024, .024) * W; pts.push([x, Math.min(y, p[1])]);
        if (Math.random() < .3) { var sx = x, sy = y, s = [[x, y]], dir = Math.random() < .5 ? -1 : 1; for (var m = 0; m < 4; m++) { sx += dir * rnd(.008, .03) * W; sy += rnd(.01, .035) * H; s.push([sx, sy]); } side.push(s); } }
      bolts.push({p: pts, s: side, life: -b * .09, max: .5, w: 1 + big * .35}); }
    if (!calm()) white = Math.max(white, .16 + .1 * big);
  }

  function drawShot(s) {
    var p = (time - s.t0) / s.d; if (p < 0) return true; if (p >= 1) return false;
    var u = H / 100, x, y, i, a;
    if (s.el === "storm") {                // a thunder cloud gathers over the rival
      g.globalCompositeOperation = "source-over"; for (i = 0; i < 7; i++) { a = i / 6 - .5; glow(s.x1 + a * 25 * u * Math.min(1, p * 2), H * .055 + Math.cos(a * 5 + s.s) * u, (7 + 3 * Math.cos(a * 4)) * u, i % 2 ? "#2b2647" : "#453d70", Math.min(1, p * 2.5)); }
      g.globalCompositeOperation = "lighter"; if (Math.sin(time * 50) > .3) glow(s.x1, H * .07, 11 * u, "#a98cff", .5 * p); return true;
    }
    if (s.el === "comet") {
      var e = p * p; x = s.x0 + (s.x1 - s.x0) * e; y = s.y0 + (s.y1 - s.y0) * e;
      for (i = 0; i < 34; i++) { var b = Math.max(0, e - i * .013); glow(s.x0 + (s.x1 - s.x0) * b, s.y0 + (s.y1 - s.y0) * b, (8 - i * .2) * u, i < 8 ? "#eaffd0" : i < 18 ? "#8fe07a" : "#2f9a63", .34 - i * .009); }
      glow(x, y, 15 * u, "#d8ffb0", .8); glow(x, y, 6 * u, "#ffffff", 1); if (chance(50)) burst(x, y, 3, 14, ["#ffffff", "#c8ffb0", "#ffe27a"], {size: .9, life: .7}); return true;
    }
    x = s.x0 + (s.x1 - s.x0) * p; y = s.y0 + (s.y1 - s.y0) * p - Math.sin(p * 3.14) * H * (s.el === "fire" ? .13 : .03);
    if (s.el === "fire") {
      var r = (3.2 + 2.1 * s.big) * u;
      for (i = 0; i < 3 && parts.length < 800; i++) if (chance(38)) parts.push({k: "flame", x: x + rnd(-.4, .4) * r, y: y + rnd(-.4, .4) * r, vx: rnd(-3, 3) * u, vy: -rnd(1, 7) * u, r: r * rnd(.45, .95), life: 0, max: rnd(.25, .6), c: ["#ff5a1f", "#ff8a35", "#ffc04d"][i]});
      glow(x, y, r * 2.7, "#ff5a1f", .55); glow(x, y, r * 1.6, "#ff9a3d", .95); glow(x, y, r * .95, "#fff0b8", 1); return true;
    }
    // ice shards
    var dir = Math.atan2(s.y1 - s.y0 - Math.cos(p * 3.14) * H * .09, s.x1 - s.x0), n = 2 + s.big * 2; glow(x, y, 9 * u, "#5fc4ff", .5);
    if (parts.length < 800 && chance(50)) parts.push({k: "spark", x: x, y: y + rnd(-2, 2) * u, vx: rnd(-3, 3) * u, vy: rnd(-3, 5) * u, r: .5 * u, life: 0, max: .6, c: "#d8f6ff", grav: 9 * u});
    g.globalCompositeOperation = "source-over"; g.globalAlpha = 1;
    for (i = 0; i < n; i++) { var off = (i - (n - 1) / 2) * 1.9 * u, back = Math.abs(i - (n - 1) / 2) * 2.6 * u, L = (4 + s.big) * u;
      g.save(); g.translate(x, y); g.rotate(dir); g.translate(-back, off + Math.sin(time * 9 + i) * .4 * u); g.fillStyle = "#dff7ff"; g.beginPath(); g.moveTo(L, 0); g.lineTo(-L * .3, -.95 * u); g.lineTo(-L * .8, 0); g.fill(); g.fillStyle = "#63bdf0"; g.beginPath(); g.moveTo(L, 0); g.lineTo(-L * .3, .95 * u); g.lineTo(-L * .8, 0); g.fill(); g.restore(); }
    g.globalCompositeOperation = "lighter"; return true;
  }
  function drawPart(p, dt) {
    p.life += dt; if (p.life >= p.max) return false; if (p.life < 0) return true;
    var k = 1 - p.life / p.max;
    if (p.k === "leaf") { var w = p.orb, u = w.h / 100; p.a += p.w * dt; p.x = w.x + Math.cos(p.a) * p.rad; p.y = w.y - (p.y0 + p.life / p.max * 78) * u + Math.sin(p.a) * p.rad * .25;
      g.globalCompositeOperation = "source-over"; g.globalAlpha = Math.min(1, k * 2); g.fillStyle = p.c; g.beginPath(); g.ellipse(p.x, p.y, p.r, p.r * .45, p.a * 1.5, 0, 6.3); g.fill(); return true; }
    p.vy += (p.grav || 0) * dt; p.x += p.vx * dt; p.y += p.vy * dt; p.vx *= .985;
    if (p.k === "flame") { g.globalCompositeOperation = "lighter"; glow(p.x, p.y, p.r * (.45 + .8 * k), p.c, k * .7); }
    else if (p.k === "smoke") { g.globalCompositeOperation = "source-over"; glow(p.x, p.y, p.r * (2.2 - k), p.c, k * .35); }
    else if (p.k === "shard") { p.a += p.w * dt; g.globalCompositeOperation = "source-over"; g.globalAlpha = Math.min(1, k * 2); g.fillStyle = p.c; g.save(); g.translate(p.x, p.y); g.rotate(p.a); g.beginPath(); g.moveTo(p.r * 1.5, 0); g.lineTo(-p.r * .6, p.r * .6); g.lineTo(-p.r * .6, -p.r * .5); g.fill(); g.restore(); }
    else { g.globalCompositeOperation = "lighter"; glow(p.x, p.y, p.r * 2.4 * k + .5, p.c, k * 1.3); g.globalAlpha = Math.min(1, k * 1.5); g.fillStyle = "#ffffff"; g.beginPath(); g.arc(p.x, p.y, p.r * .5 * k, 0, 6.3); g.fill(); }
    return true;
  }
  function line(p, w, c) { g.strokeStyle = c; g.lineWidth = w; g.beginPath(); p.forEach(function (z, i) { if (i) g.lineTo(z[0], z[1]); else g.moveTo(z[0], z[1]); }); g.stroke(); }

  // ---------- one picture ----------
  function frame(now) {
    if (!root) return;
    raf = requestAnimationFrame(frame);
    if (!Perf.ready(now, last, true) || !root.clientWidth) return;      // (behind the menu: it waits)
    var dt = clamp((now - last) / 1000, 0, .1); last = now; time += dt; q = Perf.few; if (scale !== Perf.scale) layout();
    if (!st || !W) return;
    var key = cv.width + "x" + cv.height + (st.blood > 1); if (key !== bgKey) { bg = backdrop(st.blood > 1); bgKey = key; }
    var due = todo.filter(function (t) { return time >= t.at; });      // (they may add new ones)
    todo = todo.filter(function (t) { return time < t.at; }); step = dt;
    due.sort(function (a, b) { return a.at - b.at; }).forEach(function (t) { pending--; t.f(); });
    if (!pending) settle();
    var u = H / 100, i;
    g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = 1; g.globalCompositeOperation = "source-over"; g.drawImage(bg, 0, 0);
    g.setTransform(K, 0, 0, K, 0, 0);
    if (shake > .02) { g.translate(rnd(-shake, shake) * u, rnd(-shake, shake) * u); g.drawImage(bg, 0, 0, W, H); shake *= Math.pow(.015, dt); } else shake = 0;
    for (i = 0; i < 6; i++) glow(((i * .23 + time * .006 * (1 + i % 3)) % 1.4 - .2) * W, H * (.66 + .03 * (i % 3)), W * .2, st.blood > 1 ? "#6b2a3c" : "#55548f", .24);       // mist
    wiz.forEach(function (w, j) {         // torches on the towers
      [-1, 1].forEach(function (s) { var x = w.x + s * w.h * .37, y = w.y + w.h * .02, f = 1 + .13 * Math.sin(time * 13 + j * 3 + s) + .08 * Math.sin(time * 29 + s * 2 + j); g.globalAlpha = 1;
        g.fillStyle = "#33281f"; g.fillRect(x - w.h * .012, y - w.h * .15, w.h * .024, w.h * .17); g.globalCompositeOperation = "lighter"; glow(x, y - w.h * .17, w.h * .19 * f, "#ff7a26", .5); glow(x, y - w.h * .185, w.h * .055 * f, "#ffc25a", 1); glow(x, y - w.h * .215, w.h * .036 * f, "#ffe9ae", .9); g.globalCompositeOperation = "source-over"; });
    });
    g.globalAlpha = 1;
    wiz.forEach(function (w, j) {
      var a = time - w.castT; w.cast = a < .12 ? a / .12 : a < .7 ? 1 - (a - .12) / .58 : 0; if (w.won) w.cast = .25; if (!w.cast) w.castC = null;
      if (j === st.target && !w.outT) { g.globalCompositeOperation = "lighter"; g.globalAlpha = .55 + .3 * Math.sin(time * 5); g.strokeStyle = "#ff8f73"; g.lineWidth = w.h * .018; g.beginPath(); g.ellipse(w.x, w.y, w.h * .36, w.h * .062, 0, 0, 6.3); g.stroke(); g.globalCompositeOperation = "source-over"; g.globalAlpha = 1; }
      if (j === st.cur) { g.globalCompositeOperation = "lighter"; glow(w.x, w.y - w.h * .4, w.h * .85, w.c, .26 + .07 * Math.sin(time * 3)); g.globalCompositeOperation = "source-over"; g.globalAlpha = 1; }
      drawWizard(w, j); g.globalAlpha = 1;
      if (w.won && chance(18 * q)) burst(orb(w)[0], orb(w)[1], 5, 20, [w.c, "#ffffff", "#ffe9a8"], {size: .9, life: 1.3, up: 10});
    });
    g.globalCompositeOperation = "lighter"; shots = shots.filter(drawShot);
    parts = parts.filter(function (p) { return drawPart(p, dt); });
    g.globalCompositeOperation = "lighter"; g.lineJoin = g.lineCap = "round";
    bolts = bolts.filter(function (b) { b.life += dt; if (b.life >= b.max) return false; if (b.life < 0) return true;
      g.globalAlpha = (1 - b.life / b.max) * (.65 + .35 * Math.sin(b.life * 90)); line(b.p, 1.9 * u * b.w, "rgba(140,100,255,.5)"); line(b.p, .8 * u * b.w, "#cdb8ff"); line(b.p, .32 * u * b.w, "#ffffff"); b.s.forEach(function (s) { line(s, .35 * u, "#cdb8ff"); }); return true; });
    g.globalCompositeOperation = "source-over";
    if (white > .01) { g.globalAlpha = white; g.fillStyle = "#e9e4ff"; g.fillRect(-20, -20, W + 40, H + 40); white *= Math.pow(.002, dt); }
    g.textAlign = "center"; g.textBaseline = "middle"; g.lineJoin = "round";
    nums = nums.filter(function (n) { n.life += dt; if (n.life > 1.5) return false; var z = n.life < .12 ? .5 + n.life / .12 * .7 : n.life < .25 ? 1.2 - (n.life - .12) * 1.5 : 1;
      g.globalAlpha = n.life > 1 ? 2 * (1.5 - n.life) : 1; g.font = "800 " + n.r * z + 'px "Segoe UI", system-ui, sans-serif'; g.lineWidth = n.r * .2; g.strokeStyle = "rgba(5,7,16,.85)"; var y = n.y - n.life * H * .05; g.strokeText(n.t, n.x, y); g.fillStyle = n.c; g.fillText(n.t, n.x, y); return true; });
    g.globalAlpha = 1;
    wiz.forEach(function (w, j) {         // the pale part of the bar follows a moment later
      if (Math.abs(w.lag - w.hp) > .3) { w.lag = w.lag > w.hp ? Math.max(w.hp, w.lag - st.hpmax * .35 * dt) : w.hp; hud[j].querySelector(".lag").style.width = 100 * w.lag / st.hpmax + "%"; } });
  }

  // ---------- bars, state ----------
  function bars() {
    wiz.forEach(function (w, i) {
      var h = hud[i], p = w.hp / st.hpmax, b = h.querySelector(".hp"); b.style.width = 100 * p + "%"; b.className = "hp" + (p < .25 ? " low" : p < .5 ? " mid" : "");
      h.querySelector("b").textContent = w.hp;
      h.querySelector(".wz-st").innerHTML = (w.shield ? '<span class="sh">Shield ' + w.shield + "</span>" : "") + (w.burn ? '<span class="bu">Burning</span>' : "") + (w.frozen ? '<span class="fr">Frozen</span>' : "");
      h.classList.toggle("out", !!w.outT);
    });
  }
  function settle() {                      // nothing is flying: show exactly what the program says
    var ch = false;
    st.wizards.forEach(function (z, i) { var w = wiz[i], b = z.burn > 0 && !st.over ? 1 : 0;
      if (w.hp !== z.hp || w.shield !== z.shield || w.burn !== b || w.frozen !== z.frozen || !!w.outT !== z.out) { ch = true; w.hp = z.hp; w.shield = z.shield; w.burn = b; w.frozen = z.frozen; if (z.out && !w.outT) w.outT = time; if (!z.out) w.outT = 0; } });
    wiz.forEach(function (w, i) { w.won = st.over && !st.wizards[i].out; });
    if (st.lost) root.querySelector(".wz-end").classList.add("show");
    if (ch) bars();
  }
  function read(s) { st = s.special; st.cur = s.finished ? -1 : s.cur; st.over = s.finished; }

  function mount(el, s) {
    read(s); root = el; shots = []; parts = []; nums = []; bolts = []; todo = []; pending = 0; shake = white = 0; lastId = st.last ? st.last.id : null;
    el.innerHTML = '<canvas></canvas><div class="wz-top"><div class="rd"></div><span class="bm"></span></div>' + st.wizards.map(function (w, i) {
      return '<div class="wz-hud" style="--c:' + (st.solo && i ? "#e0607a" : D.HEX[i]) + '"><div class="aim"></div><div class="nm">' + D.esc(w.name) + '</div><div class="wz-bar"><i class="lag"></i><i class="hp"></i><b class="num"></b></div><div class="wz-st"></div></div>'; }).join("") +
      '<div class="wz-spells"><div class="wz-grid">' + ["fire", "storm", "ice", "nature"].map(function (k) { var e = EL[k];
        return '<div class="wz-sp" style="--e:' + e.c + '"><svg viewBox="0 0 24 24" aria-hidden="true">' + ICON[k] + "</svg><b>" + e.name + "<small>" + e.at + " of the board</small></b><span>" + e.text + "</span></div>"; }).join("") +
      '</div><div class="wz-more"><b>Double</b> adds a shield &nbsp;·&nbsp; <b>Treble</b> hits three times as hard &nbsp;·&nbsp; <b>Bull</b> drops a comet on every rival</div></div>' +
      '<div class="wz-end"><h2>The Dark Wizard wins</h2><p>You lasted ' + '<span class="nr"></span></p><button type="button" class="primary again">Try again</button></div>';
    el.querySelector(".again").onclick = function () { D.act({type: "rematch"}); };
    cv = el.querySelector("canvas"); g = cv.getContext("2d"); hud = Array.prototype.slice.call(el.querySelectorAll(".wz-hud"));
    wiz = st.wizards.map(function (z, i) { return {c: st.solo && i ? "#7a2340" : D.HEX[i], dark: !!(st.solo && i), hp: z.hp, lag: z.hp, shield: z.shield, burn: z.burn > 0 ? 1 : 0, frozen: z.frozen, outT: z.out ? -9 : 0, hitT: -9, castT: -9, shT: -9, cast: 0, bob: 0, x: 0, y: 0, h: 1, f: 1}; });
    layout(); bars(); hud.forEach(function (h, i) { h.querySelector(".lag").style.width = 100 * wiz[i].hp / st.hpmax + "%"; });
    if (window.ResizeObserver) { size = new ResizeObserver(layout); size.observe(el); } else window.addEventListener("resize", layout);
    last = performance.now(); cancelAnimationFrame(raf); raf = requestAnimationFrame(frame);
  }
  function update(s, fresh) {
    if (!root) return;
    var back = st.over && !s.finished; read(s); var t = .05, me = s.cur;
    if (document.hidden) { todo = []; pending = 0; shots = []; lastId = st.last ? st.last.id : null; }
    fresh.forEach(function (i) { var c = st.casts[i]; if (!c) return; cast(me, c, t); t += .55; });
    if (!back && st.last && st.last.id !== lastId) {      // a turn has ended: fire burns, and alone the computer answers
      var L = st.last; if (fresh.length) t += .9;
      if (L.burn) { later(t, function () { tick(L.who, L.burn); }); t += .6; }
      if (L.reply.length) { t += .3; L.reply.forEach(function (c) { cast(1, c, t); t += 1.05; }); if (L.cpu_burn) later(t + .3, function () { tick(1, L.cpu_burn); }); }
    }
    lastId = st.last ? st.last.id : null;
    root.querySelector(".rd").textContent = "Round " + st.round;
    var bm = root.querySelector(".bm"); bm.className = "bm" + (st.blood > 1 ? " on" : ""); bm.textContent = st.blood > 1 ? "Blood moon: all damage x" + st.blood : "Blood moon in round " + st.blood_round + ": all damage doubles";
    root.querySelector(".nr").textContent = s.players[0].turns + (s.players[0].turns === 1 ? " round" : " rounds");
    if (!st.lost) root.querySelector(".wz-end").classList.remove("show");
    hud.forEach(function (h, i) { h.classList.toggle("act", i === st.cur); h.classList.toggle("tgt", i === st.target && i !== st.cur); h.querySelector(".aim").textContent = i === st.cur ? "Throwing" : "Target"; });
  }
  function tick(i, d) { var w = wiz[i], p = chest(w); w.hp = Math.max(0, w.hp - d); w.hitT = time; w.hitC = "#ff7a2c"; w.burn = 0; burst(p[0], p[1] + w.h * .2, 40, 22, ["#ffc04d", "#ff7a2c"], {up: 14, size: 1.2, grav: -10}); number(p[0], p[1] - w.h * .1, "Burn −" + d, "#ffb06b", 0); bars(); }

  return {
    rule: "Last wizard standing wins",
    mount: mount, update: update,
    unmount: function () { cancelAnimationFrame(raf); raf = 0; if (size) size.disconnect(); else window.removeEventListener("resize", layout); size = null; root = null; bg = null; todo = []; parts = []; shots = []; },
    overlay: function () {                 // the four spells on the real board
      return Object.keys(EL).map(function (k) { var e = EL[k], p = [Math.sin(e.a * Math.PI / 180) * 64, -Math.cos(e.a * Math.PI / 180) * 72];
        return '<path d="' + D.arc(16, 170, e.a - 45, e.a + 45) + '" fill="' + e.c + '" fill-opacity=".34" stroke="#05080c" stroke-width="3"/><path d="' + D.arc(194, 203, e.a - 44, e.a + 44) + '" fill="' + e.c + '"/><text class="wz-word" x="' + p[0] + '" y="' + p[1] + '" fill="' + e.c + '">' + e.name + "</text>"; }).join("");
    },
    slot: function (s, i) {
      var c = s.special.casts[i]; if (!c || c.el === "miss") return "–";
      var d = c.hits.reduce(function (n, h) { return n + h.dmg; }, 0), b = c.hits.reduce(function (n, h) { return n + h.block; }, 0);
      return c.el === "nature" ? (c.heal ? "+" + c.heal + " health" : "+" + c.shield + " shield") : d || !b ? d + " damage" : "blocked";
    },
    sum: function (s) {
      var x = s.special;
      return '<div class="sum"><span>Damage</span><b class="num">' + x.dmg + "</b></div>" + (x.heal ? '<div class="sum"><span>Healed</span><b class="num">' + x.heal + "</b></div>" : "") +
        (x.half && !s.turn.length ? '<div class="hintline big">You are frozen: your first dart has half power.</div>' : "");
    }
  };
};
