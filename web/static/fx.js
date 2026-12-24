// Effects drawn over the whole page: sparks, explosions, lightning, shockwaves, flying points, embers.
// FX.hit(x, y, {...}) starts one at a screen position. FX.heat(0..4) sets how wild the background is.
window.FX = (function () {
  "use strict";
  var cv = document.getElementById("fx"), g = cv.getContext("2d");
  var parts = [], rings = [], bolts = [], texts = [], heat = 0, raf = 0, last = 0, shake = 0, ember = 0, quality = 1, W = 1, H = 1, k0 = 1;
  var MAX = 900;
  var less = !!(window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches);
  var api = {calm: less};

  function size() { W = innerWidth; H = innerHeight; k0 = Perf.scale; cv.width = Math.round(W * k0); cv.height = Math.round(H * k0); }
  addEventListener("resize", size); size();
  function rnd(a, b) { return a + Math.random() * (b - a); }
  function unit() { return Math.min(W, H) / 100; }
  function wake() { if (document.hidden) { parts = []; rings = []; bolts = []; texts = []; } if (!raf) { last = performance.now(); raf = requestAnimationFrame(step); } }

  function burst(x, y, n, speed, colors, o) {
    o = o || {}; var u = unit();
    n = Math.ceil(n * (api.calm ? .2 : quality));
    for (var i = 0; i < n && parts.length < MAX; i++) {
      var a = rnd(0, 6.283), v = speed * u * Math.pow(Math.random(), .5);
      parts.push({x: x, y: y, vx: Math.cos(a) * v, vy: Math.sin(a) * v - (o.up || 0) * u, r: rnd(.25, o.size || .7) * u,
        life: 0, max: rnd(.45, o.life || 1.1), c: colors[i % colors.length], grav: (o.grav == null ? 60 : o.grav) * u, coin: o.coin, spin: rnd(0, 6)});
    }
  }
  function ring(x, y, to, c, w, t) { rings.push({x: x, y: y, to: to * unit(), c: c, w: w * unit(), life: 0, max: t}); }
  function lightning(x, y, n, len, c) {
    for (var i = 0; i < n; i++) {
      var a = 6.283 * i / n + rnd(-.2, .2), p = [[x, y]], d = 0, L = len * unit() * rnd(.7, 1.1), px = x, py = y;
      while (d < L) { var s = rnd(2, 5) * unit(); d += s; px += Math.cos(a) * s + rnd(-2, 2) * unit(); py += Math.sin(a) * s + rnd(-2, 2) * unit(); p.push([px, py]); }
      bolts.push({p: p, c: c, life: -i * .02, max: .45});
    }
  }
  function text(x, y, t, c, px, delay, life) {
    var m = 14 * unit();
    texts.push({x: Math.max(m, Math.min(W - m, x)), y: Math.max(12 * unit(), y), t: t, c: c, px: px * unit(), life: -(delay || 0), max: life || 1.6});
  }
  function quake(k) { if (!api.calm) shake = Math.max(shake, k); }

  function step(now) {
    raf = 0; if (!Perf.ready(now, last, true)) { raf = requestAnimationFrame(step); return; }
    var dt = Math.min(.15, (now - last) / 1000); last = now; quality = Perf.few; if (k0 !== Perf.scale) size();
    g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, cv.width, cv.height); g.setTransform(k0, 0, 0, k0, 0, 0);
    var u = unit();
    if (heat > 0 && !api.calm && !document.hidden) {        // embers rising from the bottom
      ember += dt * [0, 7, 18, 38, 70][heat] * quality;
      while (ember > 1) { ember--;
        if (parts.length < MAX * .6) parts.push({x: rnd(0, W), y: H + u, vx: rnd(-3, 3) * u, vy: -rnd(12, 22 + heat * 9) * u, r: rnd(.15, .35 + heat * .1) * u,
          life: 0, max: rnd(1.2, 2.6), c: ["#ffb347", "#ff7a3c", "#ffd76a", "#ff4d4d"][Math.floor(Math.random() * Math.min(4, heat + 1))], grav: -4 * u}); }
    }
    g.globalCompositeOperation = "lighter";
    parts = parts.filter(function (p) {
      p.life += dt; if (p.life >= p.max) return false;
      p.vy += p.grav * dt; p.x += p.vx * dt; p.y += p.vy * dt; p.vx *= .985;
      var k = 1 - p.life / p.max; g.globalAlpha = Math.min(1, k * 1.6); g.fillStyle = p.c;
      g.beginPath();
      if (p.coin) g.ellipse(p.x, p.y, p.r * Math.max(.15, Math.abs(Math.cos(p.spin + p.life * 9))), p.r, 0, 0, 6.283);
      else g.arc(p.x, p.y, Math.max(.4, p.r * k), 0, 6.283);
      g.fill(); return true;
    });
    rings = rings.filter(function (r) {
      r.life += dt; if (r.life >= r.max) return false;
      var k = r.life / r.max, e = 1 - Math.pow(1 - k, 3);
      g.globalAlpha = 1 - k; g.strokeStyle = r.c; g.lineWidth = Math.max(.5, r.w * (1 - k));
      g.beginPath(); g.arc(r.x, r.y, Math.max(1, r.to * e), 0, 6.283); g.stroke(); return true;
    });
    bolts = bolts.filter(function (b) {
      b.life += dt; if (b.life >= b.max) return false; if (b.life < 0) return true;
      g.globalAlpha = 1 - b.life / b.max; g.lineJoin = "round";
      [[b.c, 1.1], ["#ffffff", .35]].forEach(function (s) {
        g.strokeStyle = s[0]; g.lineWidth = s[1] * u; g.beginPath();
        b.p.forEach(function (q, i) { if (i) g.lineTo(q[0], q[1]); else g.moveTo(q[0], q[1]); }); g.stroke();
      });
      return true;
    });
    g.globalCompositeOperation = "source-over";
    g.textAlign = "center"; g.textBaseline = "middle"; g.lineJoin = "round";
    texts = texts.filter(function (t) {
      t.life += dt; if (t.life >= t.max) return false; if (t.life < 0) return true;
      var k = t.life / t.max, z = t.life < .12 ? .5 + t.life / .12 * .65 : t.life < .22 ? 1.15 - (t.life - .12) * 1.5 : 1;
      g.globalAlpha = k > .7 ? (1 - k) / .3 : 1;
      g.font = "800 " + Math.round(t.px * z) + 'px "Segoe UI", system-ui, sans-serif';
      g.lineWidth = t.px * .16; g.strokeStyle = "rgba(8,11,16,.85)";
      var y = t.y - k * 9 * u; g.strokeText(t.t, t.x, y); g.fillStyle = t.c; g.fillText(t.t, t.x, y); return true;
    });
    g.globalAlpha = 1;
    var el = document.querySelector("main");
    if (shake > .02) { el.style.transform = "translate(" + rnd(-shake, shake) * u + "px," + rnd(-shake, shake) * u + "px)"; shake *= Math.pow(.02, dt); }
    else if (shake) { shake = 0; el.style.transform = ""; }
    if (parts.length || rings.length || bolts.length || texts.length || shake || (heat > 0 && !api.calm)) raf = requestAnimationFrame(step);
  }

  // o: {kind: miss|single|double|treble|bull, color, points: "+1,200", big: 0..1, hot, jackpot, tags: []}
  api.hit = function (x, y, o) {
    texts.forEach(function (t) { t.life = Math.max(t.life, t.max * .75); });     // the last dart's text makes room
    var big = o.big || 0, fire = ["#ffd76a", "#ff9f43", "#ff5e3a", "#ffffff"], c = o.color;
    if (o.kind === "miss") { burst(x, y, 14, 18, ["#93a2b4", "#5b6b7e"], {size: .5}); ring(x, y, 8, "#93a2b4", .6, .5); }
    else if (o.kind === "single") { burst(x, y, 34 + 50 * big, 34 + 25 * big, [c, "#ffffff", c], {}); ring(x, y, 12 + 10 * big, c, 1, .5); quake(.25 + big * .7); }
    else if (o.kind === "double") { lightning(x, y, 6 + Math.round(4 * big), 26 + 16 * big, "#7dd3fc"); burst(x, y, 40, 40, ["#7dd3fc", "#ffffff"], {grav: 20}); ring(x, y, 22, "#7dd3fc", 1.4, .55); quake(.7 + big * .6); }
    else if (o.kind === "treble") { burst(x, y, 130, 62 + 20 * big, fire, {size: 1.1, life: 1.4}); ring(x, y, 30, "#ff9f43", 3, .6); ring(x, y, 18, "#ffffff", 1.4, .4); quake(1.1 + big); }
    else { ring(x, y, 60, "#4ade80", 4, .9); ring(x, y, 95, "#ffffff", 1.6, 1.2); ring(x, y, 130, "#4ade80", 1.2, 1.5); burst(x, y, 150, 75, ["#4ade80", "#ffffff", "#ff5e5e"], {size: 1, life: 1.5, grav: 20}); quake(1.6 + big); }
    if (o.hot) { burst(x, y, 80, 48, fire, {up: 22, size: 1.2, life: 1.5, grav: -20}); ring(x, y, 40, "#ff5e3a", 2.4, .8); }
    if (o.jackpot) { burst(x, y, 150, 80, ["#ffd76a", "#ffbf1f", "#fff2b8"], {coin: true, size: 1.7, life: 2.4, up: 30, grav: 80}); text(x, y - 20 * unit(), "JACKPOT!", "#ffd76a", 10, .15, 2.2); quake(1.8); }
    if (o.points) text(x, y - 7 * unit(), o.points, o.kind === "miss" ? "#93a2b4" : "#ffffff", 5.5 + 5 * big, .05, 1.9);
    (o.tags || []).slice(0, 5).forEach(function (t, i) { text(x, y + (3 + i * 4.2) * unit(), t, "#ffd76a", 3, .25 + i * .14, 1.9); });
    wake();
  };
  api.power = function (x, y, c) { ring(x, y, 34, c, 2, .8); burst(x, y, 60, 40, [c, "#ffffff"], {grav: 0, life: 1.2}); wake(); };
  api.confetti = function () {
    for (var k = 0; k < 5; k++) burst(W * (.1 + .2 * k), H * .35, 70, 60, ["#38bdf8", "#fb923c", "#a3e635", "#c084fc", "#ffd76a"], {life: 2.6, size: 1.1, up: 25});
    wake();
  };
  api.heat = function (h) { heat = h; if (h > 0) wake(); };
  api.stop = function () { parts = []; rings = []; bolts = []; texts = []; heat = 0; };
  return api;
})();
