// The picture of The Floor is Lava: a volcano cave, a rock pillar per player that rises with the points, and lava below.
window.PARTY = window.PARTY || {};
window.PARTY.lava = function (D) {
  "use strict";
  var HEX = D.HEX, box, cv, g, lava, hud, raf = 0, last = 0, T = 0, st = null, W = 0, H = 0, wall = null, stone = null;
  var P = [], bits = [], texts = [], drips = [], lv = 0, cam = -20, span = 110, quake = 0, seen = null;

  // ---- textures, made once
  function noise(seed, px, py) {           // smooth noise that repeats every px, py cells
    var v = []; for (var i = 0; i < px * py; i++) { seed = (seed * 16807) % 2147483647; v.push(seed / 2147483647); }
    return function (x, y) {
      var xi = Math.floor(x), yi = Math.floor(y), fx = x - xi, fy = y - yi; fx = fx * fx * (3 - 2 * fx); fy = fy * fy * (3 - 2 * fy);
      function a(i, j) { return v[((yi + j) % py + py) % py * px + ((xi + i) % px + px) % px]; }
      return (a(0, 0) * (1 - fx) + a(1, 0) * fx) * (1 - fy) + (a(0, 1) * (1 - fx) + a(1, 1) * fx) * fy;
    };
  }
  function texture(w, h, f) {
    var c = document.createElement("canvas"); c.width = w; c.height = h;
    var q = c.getContext("2d"), im = q.createImageData(w, h), d = im.data;
    for (var y = 0, k = 0; y < h; y++) for (var x = 0; x < w; x++, k += 4) { var p = f(x / w, y / h); d[k] = p[0]; d[k + 1] = p[1]; d[k + 2] = p[2]; d[k + 3] = 255; }
    q.putImageData(im, 0, 0); return c;
  }
  function makeTextures() {
    var n1 = noise(11, 5, 4), n2 = noise(29, 11, 9), n3 = noise(47, 27, 23), n4 = noise(83, 64, 60);
    function rock(u, v) { return n1(u * 5, v * 4) * .5 + n2(u * 11, v * 9) * .27 + n3(u * 27, v * 23) * .15 + n4(u * 64, v * 60) * .08; }
    wall = texture(420, 420, function (u, v) {
      var a = rock(u, v), b = rock(u + .012, v + .016), r = Math.abs(2 * (n2(u * 11 + 3, v * 9) * .6 + n3(u * 27, v * 23) * .4) - 1);
      var l = 26 + 46 * a + (a - b) * 620; if (r < .07) l *= .35 + r * 9;      // light from the side, dark cracks
      l = Math.max(4, Math.min(120, l)); return [l * 1.02, l * .80, l * .76];
    });
    stone = texture(150, 600, function (u, v) {                               // basalt: upright columns
      var k = u * 5 + .25 * (n2(u * 3, v * 9) - .5), c = Math.floor(k), e = k - c, s = [.8, 1.12, .95, 1.2, .74, 1][((c % 6) + 6) % 6];
      var a = rock(u, v), l = (58 + 60 * a) * s * (1 - .55 * Math.pow(Math.abs(2 * e - 1), 5));
      var j = (v * 9 + [0, .43, .77, .2, .61, .9][((c % 6) + 6) % 6]) % 1; if (j < .035) l *= .45; else if (j < .06) l *= 1.25;
      l *= 1 - .5 * Math.pow(Math.abs(2 * u - 1), 3); return [l, l * .88, l * .86];
    });
  }
  function rnd(a, b) { return a + Math.random() * (b - a); }

  // ---- a climber with a lamp on the helmet; mood: 0 calm, 1 scared, 2 cheering, 3 falling
  function man(x, y, k, c, mood, t) {
    var up = mood === 2 ? Math.abs(Math.sin(t * 9)) * .16 * k : 0, sh = mood === 1 ? Math.sin(t * 32) * .012 * k : 0, sway = Math.sin(t * 1.7 + x) * .02 * k;
    g.save(); g.translate(x + sh, y - up); if (mood === 3) g.rotate(Math.sin(t * 7) * .9);
    g.lineCap = "round"; g.lineJoin = "round";
    function limb(pts, w, col) { g.strokeStyle = col; g.lineWidth = w * k; g.beginPath(); pts.forEach(function (p, i) { if (i) g.lineTo(p[0] * k, p[1] * k); else g.moveTo(p[0] * k, p[1] * k); }); g.stroke(); }
    var leg = mood === 3 ? .16 : .1;
    limb([[-.05, -.42], [-leg - .02, -.2], [-leg, -.04]], .115, "#2b3340"); limb([[.05, -.42], [leg + .02, -.2], [leg, -.04]], .115, "#36404f");
    limb([[-leg, -.03], [-leg - .06, -.03]], .1, "#1a1410"); limb([[leg, -.03], [leg + .06, -.03]], .1, "#1a1410");
    var sw = sway / k, arms = mood === 2 ? [[-.3, -1.05], [.3, -1.05]] : mood === 1 || mood === 3 ? [[-.3 + .05 * Math.sin(t * 21), -.98], [.3 + .05 * Math.sin(t * 19), -.94]] : [[-.2, -.42], [.2, -.42]];
    limb([[-.13, -.7], [-.25, mood ? -.8 : -.56], arms[0]], .09, c); limb([[arms[0][0], arms[0][1]], arms[0]], .095, "#e8b48c");
    var q = g.createLinearGradient(-.17 * k, 0, .17 * k, 0); q.addColorStop(0, "rgba(0,0,0,.42)"); q.addColorStop(.45, "rgba(255,255,255,.12)"); q.addColorStop(1, "rgba(0,0,0,.34)");
    function body() { g.beginPath(); g.moveTo(-.15 * k, -.4 * k); g.quadraticCurveTo(-.2 * k, -.74 * k, -.12 * k, -.78 * k); g.lineTo(.12 * k, -.78 * k); g.quadraticCurveTo(.2 * k, -.74 * k, .15 * k, -.4 * k); g.closePath(); }
    body(); g.fillStyle = c; g.fill(); body(); g.fillStyle = q; g.fill();
    limb([[-.13, -.76], [.12, -.44]], .035, "#2a1d12"); limb([[-.14, -.43], [.14, -.43]], .05, "#2a1d12");
    limb([[.13, -.7], [.25, mood ? -.8 : -.56], arms[1]], .09, c); limb([arms[1], arms[1]], .095, "#e8b48c");
    var hx = sw * k, hy = -.92 * k;
    g.fillStyle = "#e8b48c"; g.beginPath(); g.arc(hx, hy, .135 * k, 0, 6.283); g.fill();
    g.fillStyle = "#1b1b22"; var ey = mood === 1 || mood === 3 ? .028 : .018;
    [-.05, .05].forEach(function (e) { g.beginPath(); g.ellipse(hx + e * k, hy + .01 * k, .017 * k, (Math.sin(t * .9 + x) > .985 ? .004 : ey) * k, 0, 0, 6.283); g.fill(); });
    g.strokeStyle = "#7a3b2a"; g.lineWidth = .016 * k; g.beginPath();
    if (mood === 1 || mood === 3) { g.ellipse(hx, hy + .075 * k, .028 * k, .034 * k, 0, 0, 6.283); g.fillStyle = "#5a1d18"; g.fill(); } else { g.arc(hx, hy + .045 * k, .042 * k, .25, 2.9); g.stroke(); }
    g.fillStyle = c; g.beginPath(); g.arc(hx, hy - .025 * k, .155 * k, 3.05, 6.37); g.closePath(); g.fill(); g.fillStyle = "rgba(0,0,0,.28)"; g.fillRect(hx - .175 * k, hy - .05 * k, .35 * k, .028 * k);
    var lx = hx, ly = hy - .11 * k, gl = g.createRadialGradient(lx, ly, 0, lx, ly, .3 * k); gl.addColorStop(0, "rgba(255,250,215,.95)"); gl.addColorStop(.18, "rgba(255,240,180,.5)"); gl.addColorStop(1, "rgba(255,240,180,0)");
    g.globalCompositeOperation = "lighter"; g.fillStyle = gl; g.fillRect(lx - .3 * k, ly - .3 * k, .6 * k, .6 * k);
    g.restore();
  }

  function Y(m) { return H * (1 - (m - cam) / span); }              // metres -> picture
  function puff(x, y, n, cols, sp, grav, size) { n = Math.ceil(n * (FX.calm ? .25 : Perf.few)); for (var i = 0; i < n && bits.length < 500; i++) { var a = rnd(0, 6.283), v = rnd(.2, 1) * sp * H; bits.push({x: x + rnd(-1, 1) * H * .03, y: y, vx: Math.cos(a) * v, vy: Math.sin(a) * v - sp * H * .5, g: grav * H, r: rnd(.4, 1) * size * H, t: 0, m: rnd(.6, 1.5), c: cols[i % cols.length]}); } }
  function say(i, t, c) { texts.push({i: i, t: t, c: c, a: -texts.filter(function (q) { return q.i === i && q.a < .5; }).length * .25}); }

  function frame(now) {
    raf = requestAnimationFrame(frame);
    if (!Perf.ready(now, last) || !st) return;
    var dt = Math.min(.1, (now - last) / 1000); last = now; T += dt;
    var w = box.clientWidth, h = box.clientHeight; if (!w || !h) return;
    var q = Math.min(1.5, 1150 / Math.max(w, h)) * Perf.scale; W = Math.round(w * q); H = Math.round(h * q);
    if (cv.width !== W || cv.height !== H) { cv.width = W; cv.height = H; }
    var x = st.special, n = x.players.length, top = 0;
    // the lava surges up quickly, the view follows a little later
    var drown = st.finished && n === 1, goal = x.lava;
    lv += (goal - lv) * Math.min(1, dt * 1.5);
    P.forEach(function (p, i) { if (!p.gone) top = Math.max(top, x.players[i].h); });
    var line = lv + x.next, sp = Math.max(110, (top - x.lava) * 2.3, (line - x.lava) * 1.7), c0 = x.lava - sp * .17;
    span += (sp - span) * Math.min(1, dt * (sp > span ? 3.5 : 1.2)); cam += (c0 - cam) * Math.min(1, dt * .85);
    lava.level = drown ? 1.05 : Math.max(.02, (lv - cam) / span); lava.heat = Math.min(1, .25 + (x.round - 1) * .09); lava.calm = FX.calm;
    var ly = H * (1 - lava.surface()), ny, glow = .5 + .08 * Math.sin(T * 2.1) + .05 * Math.sin(T * 5.3);

    g.setTransform(1, 0, 0, 1, 0, 0);
    if (quake > .02 && !FX.calm) { g.translate(rnd(-1, 1) * quake * H * .012, rnd(-1, 1) * quake * H * .012); quake *= Math.pow(.18, dt); }
    // cave wall, in two depths
    g.fillStyle = "#0a0708"; g.fillRect(-20, -20, W + 40, H + 40);
    [[.62, .3, .42], [1, .75, 1]].forEach(function (L, far) {
      var s = H * L[0] * .9, off = ((cam / span * H * L[1]) % s + s) % s; g.globalAlpha = L[2];
      g.save(); if (far) { g.beginPath(); mouth(); g.clip("evenodd"); }
      for (var yy = off - s; yy < H + s; yy += s) for (var xx = -s * .2; xx < W; xx += s) g.drawImage(wall, xx, yy, s + 1, s + 1);
      g.restore(); g.globalAlpha = 1;
    });
    // height marks
    g.font = "600 " + Math.round(H * .021) + 'px "Segoe UI", sans-serif'; g.textBaseline = "middle"; g.textAlign = "left";
    var stepm = span > 420 ? 100 : span > 210 ? 50 : 25;
    for (var m = Math.ceil(cam / stepm) * stepm; m < cam + span; m += stepm) if (m > 0) { var my = Y(m); g.fillStyle = "rgba(255,225,200,.16)"; g.fillRect(0, my, W * .018, 2); g.fillStyle = "rgba(255,225,200,.5)"; g.fillText(m + " m", W * .024, my); }
    // light from the lava
    var li = g.createLinearGradient(0, ly, 0, ly - H * .85); li.addColorStop(0, "rgba(255,96,20," + (.62 * glow + .12) + ")"); li.addColorStop(.35, "rgba(214,50,12," + .32 * glow + ")"); li.addColorStop(1, "rgba(90,10,0,0)");
    g.globalCompositeOperation = "lighter"; g.fillStyle = li; g.fillRect(-20, -20, W + 40, H + 40); g.globalCompositeOperation = "source-over";
    // where the lava will be after this round
    if (!st.finished) {
      ny = Y(line); g.strokeStyle = "rgba(255,150,60," + (.6 + .25 * Math.sin(T * 4)) + ")"; g.lineWidth = Math.max(2, H * .004); g.setLineDash([H * .02, H * .014]); g.lineDashOffset = -T * H * .02;
      g.beginPath(); g.moveTo(0, ny); g.lineTo(W, ny); g.stroke(); g.setLineDash([]);
    }
    // pillars and climbers
    var pw = Math.min(W / n * .5, H * .25), size = Math.min(H * .15, pw * .95);
    P.forEach(function (p, i) {
      var pl = x.players[i], px = W * (i + .5) / n + (n === 1 ? 0 : (.5 - (i + .5) / n) * W * .06), aim = p.gone ? x.lava - span * .5 : pl.h;
      if (pl.out != null && !p.gone && lv > pl.h - 3) { p.gone = T; puff(px, ly, 70, ["#ffd76a", "#ff8a2b", "#ff4d1f", "#fff1c0"], .55, .9, .009); quake = 1.2; Sound.play("lava_burn"); }
      p.h += (aim - p.h) * Math.min(1, dt * (p.gone ? .8 : 3.2)); p.x = px;
      var py = Y(p.h), hgt = Math.max(0, ly - py + H * .06), moving = Math.abs(aim - p.h) > 1.5 && !p.gone;
      if (moving && Math.random() < .5) puff(px + rnd(-.5, .5) * pw, ly, 1, ["#ffb347", "#ff6a2b"], .12, .5, .006);
      if (hgt > 0) {
        g.save(); g.beginPath();
        g.moveTo(px - pw * .5, py + pw * .05); g.lineTo(px - pw * .28, py); g.lineTo(px + pw * .3, py); g.lineTo(px + pw * .5, py + pw * .06);
        g.lineTo(px + pw * .56, py + hgt); g.lineTo(px - pw * .56, py + hgt); g.closePath(); g.clip();
        var th = pw * 4.2; for (var ty = py; ty < py + hgt; ty += th) g.drawImage(stone, px - pw * .57, ty, pw * 1.14, th + 1);
        var pg = g.createLinearGradient(0, py, 0, py + hgt); pg.addColorStop(0, "rgba(10,6,8,.28)"); pg.addColorStop(.55, "rgba(40,8,0,.25)"); pg.addColorStop(1, "rgba(255,90,20," + (.5 + .2 * glow) + ")"); g.fillStyle = pg; g.fillRect(px - pw, py, pw * 2, hgt);
        g.fillStyle = HEX[i]; g.globalAlpha = .9; g.fillRect(px - pw * .6, py + pw * .07, pw * 1.2, Math.max(3, pw * .035)); g.restore();
        g.fillStyle = "rgba(255,235,220,.22)"; g.fillRect(px - pw * .28, py, pw * .58, Math.max(1, H * .003));
      }
      var turn = i === st.cur && !st.finished, safe = pl.h > line, mood = p.gone ? 3 : st.finished && pl.out == null ? 2 : T - p.cheer < 1.1 ? 2 : safe ? 0 : 1;
      if (!p.gone || py < ly + size) man(px, py + size * .03, size, HEX[i], mood, T + i);
      if (!p.gone) {
        var ty2 = py - size * 1.32 - (mood === 2 ? size * .1 : 0);
        g.textAlign = "center"; g.lineJoin = "round"; g.strokeStyle = "rgba(8,4,4,.85)"; g.lineWidth = H * .008;
        g.font = "650 " + Math.round(H * .029) + 'px "Segoe UI", sans-serif'; g.strokeText(st.players[i].name, px, ty2 - H * .045); g.fillStyle = HEX[i]; g.fillText(st.players[i].name, px, ty2 - H * .045);
        g.font = "800 " + Math.round(H * .044) + 'px "Segoe UI", sans-serif'; g.strokeText(Math.round(p.h) + " m", px, ty2); g.fillStyle = safe || st.finished ? "#fff" : "#ffb347"; g.fillText(Math.round(p.h) + " m", px, ty2);
        if (turn) { var ay = ty2 - H * .1 - Math.abs(Math.sin(T * 3)) * H * .012; g.fillStyle = HEX[i]; g.beginPath(); g.moveTo(px - H * .016, ay); g.lineTo(px + H * .016, ay); g.lineTo(px, ay + H * .02); g.fill(); }
      }
    });
    if (!st.finished) { ny = Y(line); g.textAlign = "right"; g.fillStyle = "#ffb56b"; g.font = "650 " + Math.round(H * .024) + 'px "Segoe UI", sans-serif'; g.lineWidth = H * .007; g.strokeStyle = "rgba(8,4,4,.8)"; g.lineJoin = "round"; g.strokeText("Lava after this round", W * .985, ny - H * .02); g.fillText("Lava after this round", W * .985, ny - H * .02); }
    // embers, drips from the roof, dust
    if (Math.random() < dt * (FX.calm ? 3 : 14 * Perf.few) && bits.length < 400) bits.push({x: rnd(0, W), y: ly, vx: rnd(-.03, .03) * H, vy: -rnd(.12, .4) * H, g: -.02 * H, r: rnd(.0015, .004) * H, t: 0, m: rnd(1.5, 3.5), c: "#ff9a3c", e: 1});
    if (Math.random() < dt * .35) drips.push({x: rnd(.03, .97) * W, y: 0, v: 0});
    g.globalCompositeOperation = "lighter";
    drips = drips.filter(function (d) { d.v += H * 1.1 * dt; d.y += d.v * dt; g.strokeStyle = "#ff8a2b"; g.lineWidth = H * .005; g.beginPath(); g.moveTo(d.x, d.y - H * .02 - d.v * .02); g.lineTo(d.x, d.y); g.stroke(); if (d.y > ly) { puff(d.x, ly, 6, ["#ffb347", "#ff6a2b"], .16, .7, .004); return false; } return true; });
    bits = bits.filter(function (b) { b.t += dt; if (b.t > b.m) return false; b.vy += b.g * dt; b.x += (b.vx + (b.e ? Math.sin(b.t * 4 + b.m * 9) * H * .02 : 0)) * dt; b.y += b.vy * dt; g.globalAlpha = Math.min(1, 1.6 * (1 - b.t / b.m)); g.fillStyle = b.c; g.beginPath(); g.arc(b.x, b.y, b.r * (1 - .5 * b.t / b.m), 0, 6.283); g.fill(); return true; });
    g.globalAlpha = 1; g.globalCompositeOperation = "source-over";
    texts = texts.filter(function (t) {
      t.a += dt; if (t.a < 0) return true; if (t.a > 1.7) return false; var p = P[t.i], z = Math.min(1, t.a / .12);
      g.globalAlpha = t.a > 1.2 ? (1.7 - t.a) / .5 : 1; g.textAlign = "center"; g.font = "850 " + Math.round(H * .058 * z) + 'px "Segoe UI", sans-serif'; g.lineWidth = H * .01; g.strokeStyle = "rgba(8,4,4,.9)";
      var yy = Math.max(H * .16, Y(p.h) - size * .7 - t.a * H * .07), xx = p.x + pw * .62; g.strokeText(t.t, xx, yy); g.fillStyle = t.c; g.fillText(t.t, xx, yy); g.globalAlpha = 1; return true;
    });
    var vg = g.createRadialGradient(W / 2, H * .55, H * .35, W / 2, H * .55, Math.max(W, H) * .75); vg.addColorStop(0, "rgba(0,0,0,0)"); vg.addColorStop(1, "rgba(0,0,0,.55)"); g.fillStyle = vg; g.fillRect(-20, -20, W + 40, H + 40);
  }
  function mouth() {                       // the near wall has a wide opening: jagged edges left and right
    g.rect(-20, -20, W + 40, H + 40);
    var a = [], b = [], k; for (k = 0; k <= 14; k++) { var yy = -20 + (H + 40) * k / 14, j = Math.sin(k * 2.3 + 1) * .022 + Math.sin(k * 5.1) * .012; a.push([W * (.055 + j), yy]); b.push([W * (.945 + Math.sin(k * 1.9) * .022 + Math.sin(k * 4.7) * .012), yy]); }
    a.concat(b.reverse()).forEach(function (p, i) { if (i) g.lineTo(p[0], p[1]); else g.moveTo(p[0], p[1]); }); g.closePath();
  }

  return {
    rule: "Climb with your points, the last one standing wins",
    mount: function (el, s) {
      box = el; if (!wall) makeTextures();
      el.innerHTML = '<canvas class="lsc"></canvas><canvas class="llv"></canvas><div class="lhud"></div>';
      cv = el.querySelector(".lsc"); g = cv.getContext("2d"); hud = el.querySelector(".lhud");
      lava = Lava(el.querySelector(".llv")); lava.start();
      P = s.special.players.map(function (p) { return {h: p.h, gone: p.out != null ? 1 : 0, cheer: -9, x: 0}; });
      lv = s.special.lava; span = 140; cam = lv - 24; bits = []; texts = []; drips = []; seen = null; st = s; lava.jump(.17);
      cancelAnimationFrame(raf); last = performance.now(); raf = requestAnimationFrame(frame);
    },
    unmount: function () { cancelAnimationFrame(raf); raf = 0; if (lava) lava.free(); st = null; },
    update: function (s, fresh) {
      var x = s.special; st = s;
      fresh.forEach(function (i) {
        var d = x.darts[i], t = s.turn[i]; if (!d || !t) return;
        var p = D.where(t), k = D.kindOf(d.label);
        FX.hit(p[0], p[1], {kind: k, color: HEX[s.cur % 4], points: d.up ? "+" + d.up + " m" : "Miss", big: Math.min(1, d.up / 90), hot: d.crystal, tags: d.crystal ? ["Crystal +" + x.crystal_bonus] : []});
        if (d.crystal) Sound.play("hot");
        if (d.up) { say(s.cur, "+" + d.up, d.crystal ? "#67e8f9" : "#fff"); P[s.cur].cheer = d.up >= 40 ? T : P[s.cur].cheer; }
        if (d.knock) x.players.forEach(function (q, j) { if (j !== s.cur && q.out == null) { say(j, "−" + d.knock, "#ff8a7a"); if (P[j].x) puff(P[j].x, Y(P[j].h), 16, ["#6b5d5a", "#4a3f3d", "#8a7a74"], .3, 1.3, .008); } });
      });
      if (seen !== null && x.lava > seen) { quake = 1; FX.heat(FX.calm ? 0 : 2); setTimeout(function () { FX.heat(0); }, 2200); Sound.play("lava_rise"); }
      seen = x.lava;
      // an out player who is back (the last dart was corrected) stands on the pillar again
      P.forEach(function (p, i) { if (p.gone && x.players[i].out == null) { p.gone = 0; p.h = x.players[i].h; } });
      hud.innerHTML = s.finished ? "<span>Round <b>" + Math.max(1, x.round - 1) + "</b></span>" : "<span>Round <b>" + x.round + '</b></span><span class="rise">Lava rises <b>' + x.next + " m</b> " +
        (x.until > 1 ? "after " + x.until + " more turns" : "after this turn") + '</span><span class="cry">Crystal on <b>' + x.crystal + "</b> +" + x.crystal_bonus + " m</span>";
    },
    overlay: function (s) { return s.finished || s.complete ? "" : '<path class="crystal" d="' + D.wedge(s.special.crystal, 16, 170) + '"/>'; },
    slot: function (s, i) { var d = s.special.darts[i]; return d ? (d.up ? "+" + d.up + " m" : "–") + (d.knock ? " · knock" : "") : ""; },
    sum: function (s) {
      var up = s.special.darts.reduce(function (a, d) { return a + d.up; }, 0), p = s.special.players[s.cur];
      return '<div class="sum"><span>This turn</span><b class="num">+' + up + " m</b></div>" + (!s.finished && !p.safe ? '<div class="sum"><span class="warn">Needs ' + (s.special.lava + s.special.next + 1 - p.h) + " m more to be safe</span></div>" : "");
    }
  };
};
