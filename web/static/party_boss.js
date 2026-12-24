// Boss Fight: Magmor, a magma golem in a lava cave, drawn by code. The rules are in dartcounter/boss.py.
window.PARTY = window.PARTY || {};
window.PARTY.boss = function (D) {
  "use strict";
  var esc = D.esc, root = null, cv, g, lava = null, raf = 0, timers = [], W = 0, H = 0, S = 1, last = 0;
  var cave = null, sprites = {}, spriteKey = "", glowDot = null, st = null, was = null;
  var parts = [], texts = [], streaks = [], fall = null, drop = null, act = null;
  var pose = {flash: 0, push: 0, shake: 0, red: 0, stun: 0, hurtX: 0, blink: 3, roar: 0};
  var HEART = '<svg viewBox="0 0 24 24"><path d="M12 21S3 14.6 3 8.6A4.9 4.9 0 0 1 12 6a4.9 4.9 0 0 1 9 2.6C21 14.6 12 21 12 21z"></path></svg>';

  function rnd(a, b) { return a + Math.random() * (b - a); }
  function rng(seed) { return function () { seed = (seed * 16807) % 2147483647; return (seed & 0xfffff) / 0x100000; }; }
  function later(ms, f) { timers.push(setTimeout(f, ms)); }
  function ease(p) { return p < 0 ? 0 : p > 1 ? 1 : p * p * (3 - 2 * p); }

  // ---------- the golem's stones ----------
  // Outlines in the golem's own units (0,0 = the middle of the chest, y down, about 1000 wide). L = left, mirrored for R.
  var SHAPE = {
    torso: [[-235, -130], [-120, -185], [0, -160], [120, -185], [235, -130], [215, 60], [150, 240], [95, 420], [-95, 420], [-150, 240], [-215, 60]],
    pecL: [[-205, -125], [-105, -150], [-12, -122], [-14, 15], [-90, 62], [-200, 5]],
    belly: [[-100, 78], [0, 42], [100, 78], [86, 190], [0, 225], [-86, 190]],
    hipL: [[-135, 95], [-108, 90], [-92, 200], [-10, 245], [-20, 340], [-100, 330]],
    shoulderL: [[-400, -95], [-385, -190], [-335, -165], [-300, -250], [-255, -200], [-205, -215], [-185, -120], [-215, -40], [-300, -15], [-375, -35]],
    armL: [[-375, -50], [-265, -55], [-262, 60], [-290, 120], [-372, 118], [-400, 30]],
    foreL: [[-410, 95], [-345, 78], [-270, 100], [-245, 200], [-270, 300], [-405, 305], [-440, 200]],
    fistL: [[-435, 285], [-350, 262], [-255, 285], [-232, 360], [-275, 425], [-400, 428], [-450, 365]],
    head: [[-104, -300], [-72, -368], [0, -385], [72, -368], [104, -300], [106, -235], [74, -196], [-74, -196], [-106, -235]],
    brow: [[-112, -312], [-58, -322], [0, -286], [58, -322], [112, -312], [104, -276], [40, -262], [0, -240], [-40, -262], [-104, -276]],
    jaw: [[-86, -206], [-52, -214], [52, -214], [86, -206], [76, -150], [36, -118], [-36, -118], [-76, -150]],
    hornL: [[-92, -318], [-60, -362], [-112, -420], [-196, -446], [-250, -520], [-240, -430], [-196, -372]],
    rock: [[-90, -40], [-50, -92], [15, -100], [80, -62], [100, 10], [70, 78], [0, 100], [-72, 70], [-100, 20]],
    spikeL: [[-300, -170], [-230, -170], [-245, -330]]
  };
  var CENTER = {shoulderL: [-280, -110], armL: [-280, -40], foreL: [-335, 100], fistL: [-335, 100], jaw: [0, -215], head: [0, -170], brow: [0, -170], hornL: [0, -170]};
  function mirror(p) { return p.map(function (q) { return [-q[0], q[1]]; }).reverse(); }
  function outline(name) { return SHAPE[name] || mirror(SHAPE[name.replace(/R$/, "L")]); }
  function pivot(name) { var c = CENTER[name]; if (!c) { c = CENTER[name.replace(/R$/, "L")]; c = c ? [-c[0], c[1]] : [0, 0]; } return c; }

  function sprite(name, crack, k) {            // one stone: shaded facets, and its glowing cracks apart
    var seed = 0; for (var i = 0; i < name.length; i++) seed = seed * 31 + name.charCodeAt(i) & 0xffffff;
    var r = rng(seed + 7), P = [], src = outline(name);
    src.forEach(function (a, i) {
      var b = src[(i + 1) % src.length], len = Math.hypot(b[0] - a[0], b[1] - a[1]), m = Math.max(1, Math.round(len / 75));
      for (var j = 0; j < m; j++) { var t = j / m, o = j ? (r() - .5) * 16 : 0; P.push([a[0] + (b[0] - a[0]) * t + o, a[1] + (b[1] - a[1]) * t + o]); }
    });
    var x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9, cx = 0, cy = 0;
    P.forEach(function (p) { x0 = Math.min(x0, p[0]); y0 = Math.min(y0, p[1]); x1 = Math.max(x1, p[0]); y1 = Math.max(y1, p[1]); cx += p[0] / P.length; cy += p[1] / P.length; });
    var pad = 26, w = Math.ceil((x1 - x0 + 2 * pad) * k), h = Math.ceil((y1 - y0 + 2 * pad) * k), rx = (x1 - x0) / 2, ry = (y1 - y0) / 2;
    function canvas() { var c = document.createElement("canvas"); c.width = Math.max(2, w); c.height = Math.max(2, h); var q = c.getContext("2d"); q.scale(k, k); q.translate(pad - x0, pad - y0); q.lineJoin = q.lineCap = "round"; return [c, q]; }
    var A = canvas(), B = canvas(), q = A[1], e = B[1];
    var I = P.map(function (p) { var t = .40 + r() * .22; return [cx + (p[0] - cx) * t + (r() - .5) * 10, cy + (p[1] - cy) * t + (r() - .5) * 10]; });
    function facet(pts, lift) {
      var mx = 0, my = 0; pts.forEach(function (p) { mx += p[0] / pts.length; my += p[1] / pts.length; });
      var nx = (mx - cx) / rx, ny = (my - cy) / ry, v = (r() - .5) * .16;
      var cool = Math.max(0, -ny * .75 - nx * .3) + lift * .5, warm = Math.max(0, ny * .9) * (.55 + .45 * Math.min(1, Math.max(0, (cy + 300) / 500)));
      var a = .62 + v;
      var R = 50 * a + 52 * cool + 150 * warm, G = 42 * a + 50 * cool + 48 * warm, Bl = 48 * a + 62 * cool + 14 * warm;
      q.fillStyle = q.strokeStyle = "rgb(" + (R | 0) + "," + (G | 0) + "," + (Bl | 0) + ")"; q.lineWidth = 1.5;
      q.beginPath(); pts.forEach(function (p, i) { if (i) q.lineTo(p[0], p[1]); else q.moveTo(p[0], p[1]); }); q.closePath(); q.fill(); q.stroke();
    }
    P.forEach(function (p, i) { var j = (i + 1) % P.length; facet([p, P[j], I[i]], 0); facet([P[j], I[j], I[i]], .16); facet([I[i], I[j], [cx, cy]], .34 + r() * .1); });
    q.strokeStyle = "rgba(8,4,8,.85)"; q.lineWidth = 6; q.beginPath(); P.forEach(function (p, i) { if (i) q.lineTo(p[0], p[1]); else q.moveTo(p[0], p[1]); }); q.closePath(); q.stroke();
    var lines = [];
    function edge(a, b) {
      if (r() > crack) return;
      var mx = (a[0] + b[0]) / 2 + (r() - .5) * 22, my = (a[1] + b[1]) / 2 + (r() - .5) * 22; lines.push([a, [mx, my], b, .6 + r() * .8]);
    }
    I.forEach(function (p, i) { edge(p, I[(i + 1) % I.length]); edge(p, [cx, cy]); if (i % 2) edge(p, P[i]); });
    function draw(c, style, lw) { c.strokeStyle = style; lines.forEach(function (l) { c.lineWidth = lw * l[3]; c.beginPath(); c.moveTo(l[0][0], l[0][1]); c.lineTo(l[1][0], l[1][1]); c.lineTo(l[2][0], l[2][1]); c.stroke(); }); }
    draw(q, "rgba(15,3,3,.9)", 9); draw(q, "#8a1f08", 5);
    draw(e, "rgba(255,70,10,.16)", 30); draw(e, "rgba(255,90,20,.35)", 14); draw(e, "#ff7a1f", 6); draw(e, "#ffe08a", 2.4);
    return {base: A[0], glow: B[0], x: x0 - pad, y: y0 - pad, w: w / k, h: h / k};
  }
  var NAMES = ["torso", "hipL", "hipR", "belly", "pecL", "pecR", "spikeL", "spikeR", "shoulderL", "shoulderR", "armL", "armR", "foreL", "foreR", "fistL", "fistR", "head", "brow", "jaw", "hornL", "hornR", "rock"];
  function buildSprites() {
    var ph = st ? st.phase : 1; if (spriteKey && ph === spriteKey[0] && Math.abs(S / spriteKey[1] - 1) < .2) return; spriteKey = [ph, S];
    var k = Math.max(.12, Math.min(1.4, S));
    NAMES.forEach(function (n) { sprites[n] = sprite(n, [0, .2, .42, .72][ph], k); });
  }

  // ---------- the cave ----------
  function buildCave() {
    cave = document.createElement("canvas"); cave.width = W; cave.height = H;
    var c = cave.getContext("2d"), r = rng(4711), gr = c.createLinearGradient(0, 0, 0, H);
    gr.addColorStop(0, "#0a080e"); gr.addColorStop(.5, "#26100f"); gr.addColorStop(.85, "#7a2410"); gr.addColorStop(1, "#c2410c");
    c.fillStyle = gr; c.fillRect(0, 0, W, H);
    gr = c.createRadialGradient(W / 2, H * .52, 0, W / 2, H * .52, H * .75);
    gr.addColorStop(0, "rgba(255,120,40,.5)"); gr.addColorStop(.5, "rgba(190,50,15,.22)"); gr.addColorStop(1, "rgba(0,0,0,0)"); c.fillStyle = gr; c.fillRect(0, 0, W, H);
    [["#3a1512", .30, .9], ["#210d10", .2, .75], ["#0f090d", .1, .62]].forEach(function (L, n) {      // rock walls, far to near
      [0, 1].forEach(function (side) {
        c.fillStyle = L[0]; c.beginPath(); c.moveTo(side ? W : 0, 0);
        for (var y = 0; y <= 1.001; y += .06) { var x = W * (L[1] * (.75 + .5 * Math.abs(y - .55)) + (r() - .5) * .07); c.lineTo(side ? W - x : x, y * H); }
        c.lineTo(side ? W : 0, H); c.fill();
      });
      for (var i = 0; i < 13; i++) {                                                                  // stalactites
        var sx = W * r(), sw = W * (.02 + r() * .035), sh = H * (.05 + r() * .17) * L[2] * (.35 + Math.abs(sx / W - .5) * 1.7);
        c.beginPath(); c.moveTo(sx - sw, -2); c.lineTo(sx + sw, -2); c.lineTo(sx + sw * .3, sh * .5); c.lineTo(sx, sh); c.lineTo(sx - sw * .45, sh * .45); c.fill();
      }
    });
    gr = c.createRadialGradient(W / 2, H * .5, H * .35, W / 2, H * .5, Math.max(W, H) * .75); gr.addColorStop(0, "rgba(0,0,0,0)"); gr.addColorStop(1, "rgba(0,0,0,.6)");
    c.fillStyle = gr; c.fillRect(0, 0, W, H);
  }
  function size() {
    var w = cv.clientWidth, h = cv.clientHeight; if (!w || !h) return false;
    var k = Math.min(1, 1400 / Math.max(w, h)) * Perf.scale, nw = Math.round(w * k), nh = Math.round(h * k);
    if (nw === W && nh === H && cave) return true;
    cv.width = W = nw; cv.height = H = nh; S = Math.min(W / 1020, H / 1130); buildCave(); return true;
  }
  function ox() { return W / 2; }
  function oy() { return H * .155 + 535 * S; }                    // the chest's place on the canvas

  // ---------- effects ----------
  function spark(x, y, n, sp, c, o) {
    o = o || {}; if (FX.calm) n = Math.ceil(n * .3); n = Math.ceil(n * Perf.few);
    for (var i = 0; i < n && parts.length < 420; i++) {
      var a = o.dir == null ? rnd(0, 6.283) : o.dir + rnd(-o.wide, o.wide), v = sp * Math.sqrt(Math.random());
      parts.push({x: x, y: y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, r: rnd(.4, 1) * (o.size || 7), grow: o.grow || 0, g: o.g == null ? 900 : o.g,
        life: 0, max: rnd(.5, 1) * (o.life || 1), c: c[i % c.length], stone: o.stone, a: rnd(0, 6), va: rnd(-9, 9)});
    }
  }
  function say(t, x, y, c, px, life) { texts.push({t: t, x: x, y: y, c: c, px: px, life: 0, max: life || 1.5}); }
  function dot(c, x, y, r, a, col) {
    if (!glowDot) { glowDot = {}; }
    if (!glowDot[col]) { var k = glowDot[col] = document.createElement("canvas"); k.width = k.height = 64; var q = k.getContext("2d"), gr = q.createRadialGradient(32, 32, 0, 32, 32, 32);
      gr.addColorStop(0, "#fff"); gr.addColorStop(.25, col); gr.addColorStop(1, "rgba(0,0,0,0)"); q.fillStyle = gr; q.fillRect(0, 0, 64, 64); }
    c.globalAlpha = Math.max(0, Math.min(1, a)); c.drawImage(glowDot[col], x - r, y - r, 2 * r, 2 * r);
  }

  // Where the weak spot sits: in the same direction on the golem as its numbers have on the board
  var SPOTS = [[0, -330], [262, -150], [325, 60], [150, 170], [0, 140], [-150, 170], [-325, 60], [-262, -150]];
  function weakAt() {
    var a = D.NUM.indexOf(st.weak[1]) * 18, p = SPOTS[Math.round(a / 45) % 8];
    return [ox() + p[0] * S, oy() + p[1] * S + Math.sin(performance.now() / 700) * 7 * S];
  }

  // ---------- drawing the golem ----------
  function piece(n, dx, dy, rot, sx, sy) {
    var s = sprites[n]; if (!s) return;
    var p = pivot(n), f = fall ? fall[n] : drop && drop[n];
    if (f) { if (f.y > 1300) return; dx += f.x; dy += f.y; rot += f.r; }
    g.save(); g.translate(p[0] + dx, p[1] + dy); if (f) { g.translate(f.cx - p[0], f.cy - p[1]); g.rotate(rot); g.translate(p[0] - f.cx, p[1] - f.cy); } else g.rotate(rot);
    if (sx) g.scale(sx, sy); g.translate(-p[0], -p[1]);
    g.drawImage(s.base, s.x, s.y, s.w, s.h);
    g.globalCompositeOperation = "lighter"; g.globalAlpha = pose.glow; g.drawImage(s.glow, s.x, s.y, s.w, s.h);
    if (pose.flash > .02) { g.globalAlpha = Math.min(1, pose.flash); g.drawImage(s.base, s.x, s.y, s.w, s.h); g.drawImage(s.base, s.x, s.y, s.w, s.h); }
    g.restore();
  }
  function golem(t, dt) {
    var ph = st.phase, wild = [0, 1, 1.35, 1.8][ph], b = Math.sin(t * 1.5 * wild), b2 = Math.sin(t * 1.5 * wild - .7);
    var raise = 0, throwR = 0, jaw = .06 + .04 * b, lean = 0, dead = st.won === true;
    if (act) {
      var p = act.p, up = ease(p / .42), down = ease((p - .5) / .1), back = ease((p - .72) / .28);
      if (/Stomp|wave|Erupt/.test(act.name)) { raise = up * (1 - down) - .25 * down * (1 - back); lean = -30 * up + 60 * down * (1 - back); jaw = Math.max(jaw, .9 * up * (1 - back)); }
      else if (/Rock|Meteor/.test(act.name)) { throwR = up * (1 - down) - .3 * down * (1 - back); jaw = Math.max(jaw, .5 * up * (1 - back)); if (/Meteor/.test(act.name)) raise = throwR; }
      else { jaw = Math.max(jaw, ease(p / .3) * (1 - back)); lean = -25 * up + 45 * down * (1 - back); }
    }
    if (pose.roar > 0) { jaw = Math.max(jaw, Math.sin(Math.min(1, pose.roar) * Math.PI * .5)); raise = Math.max(raise, .35 * Math.min(1, pose.roar)); }
    pose.glow = Math.min(1, .55 + .13 * ph + .2 * Math.sin(t * 2.6 * wild) + (act ? .4 * ease(act.p / .4) * (1 - ease((act.p - .6) / .3)) : 0));
    if (dead) pose.glow = 1;
    g.save(); g.translate(ox() + pose.hurtX * S, oy()); g.scale(S, S); g.translate(0, b * 5 + pose.push * 22 + lean);
    var stun = pose.stun > 0 ? Math.sin(t * 5) * .09 : 0, noArm = ph >= 3 && !fall, noHorn = ph >= 2 && !fall;
    piece("spikeL", 0, b2 * 5, 0); piece("spikeR", 0, b2 * 5, 0);
    piece("torso", 0, 0, 0, 1 + b * .008, 1 + b * .012);
    piece("hipL", 0, 0, 0); piece("hipR", 0, 0, 0); piece("belly", 0, b * 2, 0);
    // the furnace in its chest, seen between the plates
    if (!fall) { g.globalCompositeOperation = "lighter"; dot(g, 0, -45, 120 + 18 * b, .55 + .15 * ph, "#ff6a1f"); g.globalAlpha = 1; g.globalCompositeOperation = "source-over"; }
    piece("pecL", -2 - 3 * b, b * 3, 0); piece("pecR", 2 + 3 * b, b * 3, 0);
    [-1, 1].forEach(function (d) {               // arms: shoulder, upper arm, forearm and fist
      var s = d < 0 ? "L" : "R", r = raise + (d > 0 ? throwR : 0) * (1 - Math.min(1, raise)), a = d * (.03 * b2 - r * 1.15), q = d * (.05 * b - r * .75);
      var C = pivot("shoulder" + s), E = pivot("fore" + s), ex = E[0] - C[0], ey = E[1] - C[1];
      var mx = C[0] + ex * Math.cos(a) - ey * Math.sin(a) - E[0], my = C[1] + ex * Math.sin(a) + ey * Math.cos(a) - E[1], y = b2 * 7 - r * 30;
      var U = pivot("arm" + s), ux = U[0] - C[0], uy = U[1] - C[1];
      piece("arm" + s, C[0] + ux * Math.cos(a) - uy * Math.sin(a) - U[0], C[1] + ux * Math.sin(a) + uy * Math.cos(a) - U[1] + y, a);
      if (!(d > 0 && noArm)) { piece("fore" + s, mx, my + y, a + q); piece("fist" + s, mx, my + y, a + q); }
      else { g.globalCompositeOperation = "lighter"; dot(g, E[0] + mx - 5, E[1] + my + y + 12, 62, .75 + .2 * b, "#ff7a1f"); g.globalCompositeOperation = "source-over"; g.globalAlpha = 1;
        if (Math.random() < .25 && !document.hidden) spark(ox() + (E[0] + mx) * S, oy() + (E[1] + my + y + 25) * S, 1, 60, ["#ff8a2b", "#ffd76a"], {size: 6, life: 1.2, g: 700}); }
      piece("shoulder" + s, 0, y * .8, a * .35);
    });
    // head
    var hy = b * 6 - jaw * 8, hr = stun + Math.sin(t * .7) * .025;
    piece("hornR", 0, hy, hr); if (!noHorn) piece("hornL", 0, hy, hr);
    if (!fall) {
      g.save(); g.translate(0, -170 + hy); g.rotate(hr); g.translate(0, 170);
      g.fillStyle = "#1a0503"; g.beginPath(); g.ellipse(0, -190 + jaw * 26, 66, 20 + jaw * 40, 0, 0, 6.283); g.fill();
      g.globalCompositeOperation = "lighter"; dot(g, 0, -188 + jaw * 30, 66 + jaw * 46, .35 + jaw * .65, "#ff5a14"); g.restore();
      g.globalAlpha = 1; g.globalCompositeOperation = "source-over";
    }
    piece("jaw", 0, hy + jaw * 62, hr); piece("head", 0, hy, hr);
    if (!fall) {                                  // eyes: they blink, and burn brighter when it is angry
      pose.blink -= dt; if (pose.blink < -.14) pose.blink = rnd(1.8, 5);
      var open = pose.stun > 0 ? .3 : pose.blink < 0 ? .08 : 1, col = ph === 3 ? "#ff3b1f" : ph === 2 ? "#ff7a1f" : "#ffb02e";
      g.save(); g.translate(0, -170 + hy); g.rotate(hr); g.translate(0, 170);
      [-1, 1].forEach(function (d) {
        g.globalCompositeOperation = "source-over"; g.globalAlpha = 1; g.fillStyle = "#140404"; g.beginPath(); g.moveTo(d * 20, -248); g.lineTo(d * 86, -276); g.lineTo(d * 80, -236); g.lineTo(d * 32, -228); g.fill();
        g.globalCompositeOperation = "lighter"; g.fillStyle = col; g.beginPath(); g.moveTo(d * 27, -244); g.lineTo(d * 78, -244 - 24 * open); g.lineTo(d * 74, -243 + 5 * open); g.lineTo(d * 35, -243 + 9 * open); g.fill();
        dot(g, d * 54, -248, 26 + 20 * open, .9 * open, col);
      });
      g.restore(); g.globalAlpha = 1; g.globalCompositeOperation = "source-over";
    }
    piece("brow", 0, hy - 2, hr);
    if (drop && !fall) Object.keys(drop).forEach(function (n) { piece(n, 0, 0, 0); });
    if (noHorn) { g.globalCompositeOperation = "lighter"; dot(g, -92, -345 + hy, 34, .8, "#ff7a1f"); g.globalAlpha = 1; g.globalCompositeOperation = "source-over"; }
    g.restore();
  }

  function attackArt(t) {                         // what flies at the players
    if (!act) return;
    var p = act.p, q = (p - .5) / .1, n = act.name; g.globalCompositeOperation = "lighter";
    if (/Rock/.test(n) && p > .1 && p < .62) {
      var f = Math.max(0, Math.min(1, (p - .44) / .17)), x = ox() + (360 - 360 * f) * S, y = oy() + (-330 + 400 * f * f) * S, r = (46 + 330 * f * f) * S;
      var ro = sprites.rock, z = r / 90;
      g.globalCompositeOperation = "source-over"; g.globalAlpha = 1; g.save(); g.translate(x, y); g.rotate(t * 3); g.scale(z, z); g.drawImage(ro.base, ro.x, ro.y, ro.w, ro.h);
      g.globalCompositeOperation = "lighter"; g.drawImage(ro.glow, ro.x, ro.y, ro.w, ro.h); g.drawImage(ro.glow, ro.x, ro.y, ro.w, ro.h); g.restore();
    } else if (/Fire/.test(n) && p > .36 && p < .8 && !document.hidden) {
      for (var j = 0; j < 5 * Perf.few && parts.length < 420; j++) { var an = rnd(.5, 2.64), v = rnd(350, 900) * S;
        parts.push({x: ox() + rnd(-20, 20) * S, y: oy() - 185 * S, vx: Math.cos(an) * v, vy: Math.sin(an) * v * .75, r: 16 * S, grow: 190 * S, g: 0, life: 0, max: rnd(.5, .85), c: ["#ff5a14", "#ff9f2b", "#ff3b14"][j % 3], a: 0, va: 0}); }
    } else if (/Meteor/.test(n) && p > .3 && p < .66) {
      for (var m = 0; m < 4; m++) { var u = Math.max(0, Math.min(1, (p - .3 - m * .03) / .27)); if (u <= 0 || u >= 1) continue;
        var mx = W * (.9 - m * .2 - u * .22), my = H * (-.15 + 1.1 * u * u), mr = (60 + 110 * u) * S;
        for (var k2 = 6; k2 >= 0; k2--) dot(g, mx + k2 * mr * .32, my - k2 * mr * .5, mr * (1.2 - k2 * .12), .75 - k2 * .1, k2 ? "#ff4d14" : "#ffc04d"); }
    } else if (/Erupt/.test(n) && p > .46 && p < .85 && !document.hidden) {
      for (var c = 0; c < 5; c++) spark(W * (.1 + .2 * c), H * .85, 2, 1150 * S, ["#ff5a14", "#ffb02e", "#ff3b14"], {dir: -1.57, wide: .16, size: 15 * S, life: 1.3, g: 1500 * S});
    }
    g.globalCompositeOperation = "source-over"; g.globalAlpha = 1;
    if (act.blocked && q > -1.2 && p < .85) {      // the team's blue shield
      var o = q < 0 ? .45 : 1 - ease((p - .6) / .25), R = Math.min(W, H) * (.42 + .05 * ease(q)); g.save(); g.translate(W / 2, H * .58);
      var gr = g.createRadialGradient(0, 0, R * .55, 0, 0, R); gr.addColorStop(0, "rgba(56,189,248,0)"); gr.addColorStop(1, "rgba(56,189,248," + .5 * o + ")"); g.fillStyle = gr; g.beginPath(); g.arc(0, 0, R, 0, 6.283); g.fill();
      g.strokeStyle = "rgba(186,230,253," + o + ")"; g.lineWidth = 5 * S; g.stroke(); g.lineWidth = 1.6 * S; g.strokeStyle = "rgba(125,211,252," + .55 * o + ")"; g.clip();
      var hx = R / 5; for (var yy = -6; yy <= 6; yy++) for (var xx = -4; xx <= 4; xx++) { g.beginPath(); for (var z = 0; z < 7; z++) g.lineTo((xx * 1.732 + (yy & 1) * .866) * hx + Math.sin(z * 1.047) * hx, yy * 1.5 * hx + Math.cos(z * 1.047) * hx); g.stroke(); }
      g.restore();
    }
  }

  function frame(now) {
    raf = requestAnimationFrame(frame);
    if (!Perf.ready(now, last, true)) return;
    var dt = Math.min(.1, (now - last) / 1000), t = now / 1000; last = now;
    if (!st || !size()) return;
    buildSprites();
    ["flash", "push", "red"].forEach(function (k) { pose[k] *= Math.pow(.02, dt); if (pose[k] < .01) pose[k] = 0; });
    pose.shake *= Math.pow(.01, dt); pose.hurtX *= Math.pow(.004, dt); pose.stun = Math.max(0, pose.stun - dt); pose.roar = Math.max(0, pose.roar - dt);
    if (act) { act.p += dt / act.dur; if (!act.hit && act.p >= .58) { act.hit = true; impact(); } if (act.p >= 1) act = null; }
    if (fall) Object.keys(fall).forEach(function (n) { var f = fall[n]; f.wait -= dt; if (f.wait > 0) return; f.vy += 900 * dt; f.x += f.vx * dt; f.y += f.vy * dt; f.r += f.vr * dt; });
    if (drop) { var gone = false; Object.keys(drop).forEach(function (n) { var f = drop[n]; f.vy += 1100 * dt; f.x += f.vx * dt; f.y += f.vy * dt; f.r += f.vr * dt; gone = gone || f.y > 1200; }); if (gone) drop = null; }
    if (lava) { lava.heat = Math.min(1, .25 + .2 * st.phase); lava.calm = FX.calm;
      lava.level = st.won === false && pose.drown ? .72 : act && /wave|Erupt/.test(act.name) && act.p > .4 && act.p < .75 ? .42 : st.won ? .13 : .2; }

    g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = 1; g.globalCompositeOperation = "source-over"; g.drawImage(cave, 0, 0);
    if (!FX.calm && pose.shake > .3) g.translate(rnd(-1, 1) * pose.shake * S, rnd(-1, 1) * pose.shake * S);
    g.globalCompositeOperation = "lighter"; dot(g, W / 2, H * .5, H * .62, .28 + .07 * Math.sin(t * 1.3) + .06 * st.phase, "#7a2208"); g.globalCompositeOperation = "source-over"; g.globalAlpha = 1;
    golem(t, dt);
    if (st.won == null && !act && !fall) {         // the weak spot burns on its body
      var w = weakAt(), pu = .5 + .5 * Math.sin(t * 4), rr = 62 * S; g.globalCompositeOperation = "lighter"; dot(g, w[0], w[1], rr * (1.5 + .3 * pu), .75, "#ff8a1f"); g.globalCompositeOperation = "source-over"; g.globalAlpha = 1;
      g.strokeStyle = "#ffe08a"; g.lineWidth = 5 * S; g.save(); g.translate(w[0], w[1]); g.rotate(t * .8); for (var i = 0; i < 4; i++) { g.beginPath(); g.arc(0, 0, rr * (1.1 + .12 * pu), i * 1.571 + .25, i * 1.571 + 1.3); g.stroke(); } g.restore();
    }
    if (!document.hidden && !FX.calm && Math.random() < dt * 14 * Perf.few) parts.push({x: rnd(0, W), y: H * .86, vx: rnd(-20, 20), vy: rnd(-150, -60) * S, r: rnd(2, 5) * S, grow: 0, g: -30, life: 0, max: rnd(1.5, 3.5), c: "#ff8a2b", a: 0, va: 0});
    parts = parts.filter(function (p) {
      p.life += dt; if (p.life >= p.max) return false; p.vy += p.g * dt; p.x += p.vx * dt; p.y += p.vy * dt; p.r += p.grow * dt; p.a += p.va * dt;
      var k = 1 - p.life / p.max;
      if (p.stone) { g.globalCompositeOperation = "source-over"; g.globalAlpha = Math.min(1, k * 3); g.fillStyle = p.c; g.save(); g.translate(p.x, p.y); g.rotate(p.a); g.beginPath(); g.moveTo(-p.r, -p.r * .5); g.lineTo(p.r * .3, -p.r); g.lineTo(p.r, p.r * .4); g.lineTo(-p.r * .4, p.r * .9); g.fill(); g.restore(); }
      else { g.globalCompositeOperation = "lighter"; dot(g, p.x, p.y, p.r * 2, k * (p.grow ? .38 : 1), p.c); }
      return true;
    });
    attackArt(t);
    streaks = streaks.filter(function (s) {        // the dart's bolt, from the side of the board to the golem
      s.p += dt / .2; if (s.p >= 1) { s.done(); return false; }
      g.globalCompositeOperation = "lighter"; for (var i = 0; i < 9; i++) { var q = Math.max(0, s.p - i * .05), x = s.x0 + (s.x - s.x0) * q, y = s.y0 + (s.y - s.y0) * q - Math.sin(q * 3.14) * 60 * S; dot(g, x, y, (26 - i * 2.2) * S, 1 - i * .1, s.c); } return true;
    });
    g.globalCompositeOperation = "source-over"; g.textAlign = "center"; g.textBaseline = "middle"; g.lineJoin = "round";
    texts = texts.filter(function (s) {
      s.life += dt; if (s.life >= s.max) return false; var k = s.life / s.max, z = s.life < .12 ? .5 + s.life * 5.4 : s.life < .22 ? 1.15 - (s.life - .12) * 1.5 : 1;
      var m = g.globalAlpha = k > .7 ? (1 - k) / .3 : 1; g.font = "800 " + Math.max(10, Math.round(s.px * S * z)) + 'px "Segoe UI", system-ui, sans-serif'; m = g.measureText(s.t).width / 2 + 8;
      var x = Math.max(m, Math.min(W - m, s.x)), y = s.y - k * 70 * S; g.strokeStyle = "rgba(10,4,4,.85)"; g.lineWidth = s.px * S * .18; g.strokeText(s.t, x, y); g.fillStyle = s.c; g.fillText(s.t, x, y); return true;
    });
    g.globalAlpha = 1;
    if (pose.red > .02) { var rg = g.createRadialGradient(W / 2, H / 2, H * .2, W / 2, H / 2, H * .8); rg.addColorStop(0, "rgba(220,20,20,0)"); rg.addColorStop(1, "rgba(235,25,15," + Math.min(.85, pose.red) + ")"); g.fillStyle = rg; g.fillRect(-50, -50, W + 100, H + 100); }
  }

  // ---------- what happens ----------
  function hit(s, i) {                            // dart i has landed
    var d = s.special.darts[i]; if (!d) return;
    var k = D.kindOf(d.label), w = d.weak ? weakAt() : [ox() + rnd(-170, 170) * S, oy() + rnd(-190, 190) * S], c = d.weak ? "#ffb02e" : k === "bull" ? "#4ade80" : "#e2e8f0";
    if (!d.dmg) { say(d.label === "Miss" ? "Miss" : "", ox(), oy() - 60 * S, "#93a2b4", 60, 1); return; }
    streaks.push({x0: W * 1.02, y0: H * .7, x: w[0], y: w[1], p: 0, c: c, done: function () {
      var big = Math.min(1, d.dmg / 160), n = k === "treble" || d.weak ? 26 : 12;
      pose.flash = .35 + .5 * big; pose.push = .3 + big; pose.hurtX = (w[0] < W / 2 ? 1 : -1) * (12 + 30 * big); pose.shake = Math.max(pose.shake, 6 + 18 * big);
      spark(w[0], w[1], n, (380 + 420 * big) * S, ["#3b2c30", "#57434a", "#2a1c20"], {stone: true, size: 15 * S, life: 1.4, g: 1300 * S});
      spark(w[0], w[1], n * 1.4, (420 + 500 * big) * S, ["#ff7a1f", "#ffd76a", c], {size: 9 * S, life: .8});
      say("-" + d.dmg, w[0], w[1] - 30 * S, d.weak ? "#ffd76a" : "#ffffff", 74 + 60 * big, 1.6);
      if (d.weak) say("Weak spot x2", w[0], w[1] + 55 * S, "#ffb37a", 38, 1.5);
      if (d.weak && !d.broke && !s.special.won) Sound.play("boss_hit");
      if (d.block) say("Attack blocked!", W / 2, H * .66, "#7dd3fc", 56, 1.7);
      if (d.heal) say("+1 heart", W / 2, H * .3, "#4ade80", 64, 1.7);
      if (d.broke) breakOff();
      if (s.special.won) die();
    }});
  }
  function breakOff() {
    var arm = st.phase >= 3, x = ox() + (arm ? 340 : -170) * S, y = oy() + (arm ? 190 : -430) * S;
    drop = {}; (arm ? ["foreR", "fistR"] : ["hornL"]).forEach(function (n) { drop[n] = {x: 0, y: 0, r: 0, cx: arm ? 340 : -170, cy: arm ? 250 : -430, vx: arm ? 130 : -160, vy: -380, vr: arm ? 1.6 : -2.4}; });
    pose.stun = 3; pose.shake = 34; pose.flash = 1.2; pose.roar = 1.6;
    spark(x, y, 60, 900 * S, ["#3b2c30", "#57434a", "#2a1c20", "#6b4a45"], {stone: true, size: 30 * S, life: 2, g: 1500 * S});
    spark(x, y, 70, 1000 * S, ["#ff7a1f", "#ffd76a", "#ff3b14"], {size: 14 * S, life: 1.2});
    say(arm ? "Its arm breaks off!" : "Its horn breaks off!", W / 2, H * .6, "#ffd76a", 84, 2.6); say("Too stunned to attack", W / 2, H * .68, "#ffffff", 46, 2.6);
    Sound.play("boss_break");
  }
  function die(quiet) {                            // quiet: the page was opened after it had died
    if (fall) return; fall = {}; act = null; if (!quiet) { pose.shake = 44; pose.flash = 2; }
    var skip = {}; skip.hornL = 1; skip.foreR = skip.fistR = 1;
    NAMES.forEach(function (n) { var o = outline(n), cx = 0, cy = 0; o.forEach(function (p) { cx += p[0] / o.length; cy += p[1] / o.length; });
      fall[n] = {x: 0, y: quiet || skip[n] ? 2000 : 0, r: 0, cx: cx, cy: cy, vx: cx * rnd(.5, 1.5) + rnd(-60, 60), vy: rnd(-520, -120), vr: rnd(-2.2, 2.2), wait: rnd(0, .5)}; });
    if (quiet) return;
    [0, 220, 480].forEach(function (ms) { later(ms, function () { pose.shake = 30; spark(ox() + rnd(-160, 160) * S, oy() + rnd(-250, 150) * S, 80, 1250 * S, ["#ffd76a", "#ff7a1f", "#ffffff", "#ff3b14"], {size: 20 * S, life: 1.6}); }); });
    Sound.play("boss_die");
  }
  function impact() {                              // the attack lands (or the shield takes it)
    if (!act) return;
    if (act.blocked) { pose.shake = 14; spark(W / 2, H * .58, 50, 900 * S, ["#7dd3fc", "#ffffff", "#38bdf8"], {size: 11 * S, life: .8}); say("BLOCKED!", W / 2, H * .5, "#7dd3fc", 110, 1.5); Sound.play("boss_block"); }
    else { pose.shake = 46; pose.red = 1.1; spark(W / 2, H * .75, 70, 1300 * S, ["#ff7a1f", "#ffd76a", "#ff3b14"], {size: 18 * S, life: 1}); if (act.hurt) say("-" + act.hurt + (act.hurt > 1 ? " hearts" : " heart"), W / 2, H * .5, "#ff6b6b", 110, 1.7); Sound.play("boss_hit"); }
    hud(false);
    if (st.won === false) { pose.drown = true; later(700, function () { pose.roar = 3; hud(false); }); }
  }

  // ---------- the texts and bars around it ----------
  function tiles(a, c, off) { return '<span class="btiles ' + c + (off ? " off" : "") + '">' + a.map(function (n) { return "<b>" + n + "</b>"; }).join("") + "</span>"; }
  function hud(hold) {                             // hold: hearts stay as they were until the attack lands
    if (!root || !st) return; var x = st, h = "", i, over = x.won != null;
    for (i = x.phases; i >= 1; i--) h += '<i class="' + (i < x.phase || x.won ? "gone" : "") + '"><u style="width:' + (i > x.phase ? 100 : i < x.phase ? 0 : 100 * x.hp / x.hp_max) + '%"></u></i>';
    root.querySelector(".bhp").innerHTML === h || (root.querySelector(".bhp").innerHTML = h);
    root.querySelector(".bleft").textContent = x.won ? "" : x.hp + " health" + (x.phase < x.phases ? " · then " + (x.phases - x.phase) + " more" : " · last bar");
    var n = hold && x.last ? Math.min(x.hearts_max, x.hearts + x.last.hurt) : x.hearts; h = "";
    for (i = 0; i < x.hearts_max; i++) h += '<span class="' + (i < n ? "" : "lost") + '">' + HEART + "</span>";
    var hb = root.querySelector(".bhearts"); if (hb.innerHTML !== h) hb.innerHTML = h; hb.classList.toggle("low", n === 1);
    root.querySelector(".bstand").textContent = x.stand && !over ? "Last heart: all damage x2" : "";
    var a = x.attack, rage = a.rage && !x.blocked && !x.stunned;
    h = '<div class="bcard weak"><span class="bh">Weak spot <small>double damage</small></span>' + tiles(x.weak, "o") + "</div>" +
      '<div class="bcard block' + (x.blocked || x.stunned ? " done" : rage ? " rage" : "") + '"><span class="bh">' + (x.stunned ? "Stunned <small>no attack this turn</small>" : x.blocked ? "Blocked! <small>" + esc(a.name) + "</small>" :
        (rage ? "Furious: " : "Next: ") + esc(a.name) + " <small>costs " + a.hearts + (a.hearts > 1 ? " hearts" : " heart") + "</small>") + "</span>" + (rage ? '<span class="btiles b"><b class="wide">Any treble</b></span>' : tiles(x.block, "b", x.blocked || x.stunned)) +
      '<span class="bh2">' + (x.stunned || x.blocked ? "Now go for the weak spot" : rage ? "Only a treble blocks it" : "1 hit blocks it, or any double") + "</span></div>";
    var box = root.querySelector(".binfo"); box.style.display = over ? "none" : ""; if (box.getAttribute("data-h") !== h) { box.setAttribute("data-h", h); box.innerHTML = h; }
  }
  function endCard(s) {
    var x = s.special, e = root.querySelector(".bend"); e.classList.toggle("show", x.won != null); if (x.won == null) { e.innerHTML = ""; return; }
    var rows = s.players.map(function (p, i) { return [p.name, x.players[i].damage, i]; }).sort(function (a, b) { return b[1] - a[1]; }), top = Math.max(1, rows[0][1]);
    e.className = "bend show " + (x.won ? "won" : "lost");
    e.innerHTML = "<h2>" + (x.won ? "Magmor is defeated!" : "You got burned") + "</h2><p>" + (x.won ? "In " + x.round + " rounds, with " + x.hearts + (x.hearts === 1 ? " heart" : " hearts") + " left" : esc(x.end_text)) + "</p>" +
      rows.map(function (r) { return '<div class="brow" style="--c:' + D.COLORS[r[2]] + '"><span>' + esc(r[0]) + '</span><i><u style="width:' + 100 * r[1] / top + '%"></u></i><b class="num">' + D.fmt(r[1]) + "</b></div>"; }).join("");
  }

  return {
    rule: "All together against Magmor",
    mount: function (el, s) {
      root = el; st = s.special; was = null; W = H = 0; cave = null; spriteKey = ""; parts = []; texts = []; streaks = []; act = fall = drop = null;
      pose = {flash: 0, push: 0, shake: 0, red: 0, stun: 0, hurtX: 0, blink: 3, roar: 1.5, glow: 1};
      el.innerHTML = '<canvas class="bcv"></canvas><canvas class="blava"></canvas><div class="btop"><div class="bname"><b>Magmor</b><span class="bleft num"></span></div><div class="bhp"></div>' +
        '<div class="bteam"><span class="bhearts"></span><span class="bstand"></span></div></div><div class="binfo"></div><div class="bend"></div>';
      cv = el.querySelector(".bcv"); g = cv.getContext("2d");
      lava = Lava(el.querySelector(".blava")); lava.jump(.2); lava.start();
      last = performance.now(); cancelAnimationFrame(raf); raf = requestAnimationFrame(frame); hud(false);
    },
    update: function (s, fresh) {
      if (!root) return; var x = s.special, turn = x.last ? x.last.turn : 0, old = was ? was.turn : turn; st = x;
      if (x.won !== true && fall) { fall = null; }
      if (x.won === true && (!was || !fresh.length) && !fall) die(true);
      var attack = turn > old && x.last && x.won !== true && !document.hidden;
      fresh.forEach(function (i) { later(i && fresh.length > 1 ? 350 * i : 0, function () { hit(s, i); }); });
      if (attack) {
        var wait = fresh.length ? 700 : 0, l = x.last;
        if (l.stunned) later(wait, function () { say("Magmor is furious!", W / 2, H * .5, "#ff8a4c", 70, 2); pose.stun = 0; pose.roar = 1.6; hud(false); });
        else later(wait, function () { act = {name: l.name, p: 0, dur: 1.9, blocked: l.blocked, hurt: l.hurt, hit: false}; say(l.name, W / 2, H * .3, "#ffd0b0", 60, 1.1); });
      } else if (turn < old) { act = null; pose.red = 0; }       // the last turn was taken back
      if (x.won !== false) pose.drown = false; else if (!attack) pose.drown = true;
      hud(attack && !x.last.stunned);
      var end = !!(x.won != null && was && !was.over);
      if (x.won == null) endCard(s); else if (end) later(x.won ? 2600 : 2900, function () { if (st.won != null) endCard(s); }); else endCard(s);
      was = {turn: turn, over: x.won != null};
    },
    unmount: function () { cancelAnimationFrame(raf); raf = 0; timers.forEach(clearTimeout); timers = []; if (lava) lava.free(); lava = null; root = null; cave = null; sprites = {}; spriteKey = ""; },
    overlay: function (s) {
      var x = s.special, m = ""; if (x.won != null) return "";
      x.weak.forEach(function (n) { m += '<path class="bw" d="' + D.wedge(n, 16, 170) + '"/>'; });
      if (x.attack.rage && !x.blocked && !x.stunned) m += '<circle class="bd" r="103"/>';
      else if (!x.blocked && !x.stunned) { x.block.forEach(function (n) { m += '<path class="bb" d="' + D.wedge(n, 16, 170) + '"/>'; }); m += '<circle class="bd" r="166"/>'; }
      return m;
    },
    slot: function (s, i) {
      var d = s.special.darts[i]; if (!d) return "";
      return !d.dmg ? "no damage" : d.dmg + " damage" + (d.weak ? '<br><b class="bow">Weak spot</b>' : d.block ? '<br><b class="bob">Shield</b>' : d.heal ? '<br><b class="yes">+1 heart</b>' : "");
    },
    sum: function (s) {
      var x = s.special;
      return '<div class="sum"><span>Damage this turn</span><b class="num">' + D.fmt(x.turn_damage) + "</b></div>" + (x.won == null && !s.turn.length ?
        '<div class="hintline big">Hit <b class="bow">orange</b> to hurt it, ' + (x.attack.rage ? '<b class="bob">any treble</b>' : '<b class="bob">blue</b>') + ' to block its attack. A bull gives a heart back.</div>' : "");
    },
    side: function (s) {
      if (s.players.length < 2) return "";
      return '<div class="bpl n' + s.players.length + '">' + s.players.map(function (p, i) {
        return '<div class="' + (p.active ? "active" : "") + '" style="--c:' + D.COLORS[i] + '"><span>' + esc(p.name) + '</span><b class="num">' + D.fmt(s.special.players[i].damage) + "</b></div>"; }).join("") + "</div>";
    }
  };
};
