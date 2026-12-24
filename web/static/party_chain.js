// Chain Reaction (the rules are in dartcounter/chain.py): every number is a cell that fills up with energy and explodes.
window.PARTY = window.PARTY || {};
window.PARTY.chain = function (D) {
  "use strict";
  var NUM = D.NUM, HEX = D.HEX, fx = BoardFX(D), g, st = null, hud, on = [], flash = [], tex = [], layer = null, old = true, back = null, combo = null, key = "";
  var HOT = ["#38bdf8", "#67e8f9", "#fde047", "#fb923c", "#fb5e3a", "#f472b6", "#ffffff"];

  function cell(q, n, lv) {                   // one number at charge 0, 1 or 2 (1: the inner half glows, 2: all of it, nearly full)
    var i = NUM.indexOf(n), dark = i % 2 === 0, c = lv === 2 ? ["#ffb02e", "#e2470f"] : ["#5be0ff", "#0b62b8"];
    q.beginPath(); fx.wedge(q, n, 16, 171, .003); q.fillStyle = dark ? "#10151d" : "#1c2530"; q.fill();
    [[18, 97, lv >= 1], [109, 160, lv >= 2]].forEach(function (b) {
      q.beginPath(); fx.wedge(q, n, b[0], b[1], -.018 - 1.4 / b[0] * .5);
      if (b[2]) { var f = q.createRadialGradient(0, 0, b[0], 0, 0, b[1]); f.addColorStop(0, c[1]); f.addColorStop(.75, c[0]); f.addColorStop(1, "#ffffff"); q.save(); q.shadowColor = c[0]; q.shadowBlur = 9 * fx.R / 200; q.fillStyle = f; q.fill(); q.restore(); }
      else { q.fillStyle = "rgba(120,160,190,.09)"; q.fill(); q.lineWidth = .8; q.strokeStyle = "rgba(140,180,210,.28)"; q.stroke(); } });
    [[99, 107], [162, 170]].forEach(function (b) { q.beginPath(); fx.wedge(q, n, b[0], b[1], .002); q.fillStyle = dark ? "#b3372e" : "#1f8a52"; q.fill(); });
  }
  function resize() {
    g = fx.g; tex = [0, 1, 2].map(function (lv) { return fx.board(function (q) { NUM.forEach(function (n) { cell(q, n, lv); }); }); });
    back = fx.board(function (q) { fx.ring(q); }); old = true; layer = null;
  }
  function redraw() {
    layer = fx.board(function (q) {
      var s = tex[0].width * 200 / fx.R; q.drawImage(back, -s / 2, -s / 2, s, s);
      [0, 1, 2].forEach(function (lv) { var any = false; q.save(); q.beginPath(); NUM.forEach(function (n, k) { if (Math.min(2, Math.max(0, on[k])) === lv) { any = true; fx.wedge(q, n, 15, 171.5, .002); } }); if (any) { q.clip(); q.drawImage(tex[lv], -s / 2, -s / 2, s, s); } q.restore(); });
      q.strokeStyle = "rgba(170,195,215,.55)"; q.lineWidth = .8; [16, 98, 108, 161, 170.6].forEach(function (r) { q.beginPath(); q.arc(0, 0, r, 0, 6.3); q.stroke(); });
      NUM.forEach(function (n, i) { var a = (i * 18 + 9) * Math.PI / 180; q.beginPath(); q.moveTo(16 * Math.sin(a), -16 * Math.cos(a)); q.lineTo(171 * Math.sin(a), -171 * Math.cos(a)); q.stroke(); });
      q.fillStyle = "#1f8a52"; q.beginPath(); q.arc(0, 0, 15.6, 0, 6.3); q.fill(); q.fillStyle = "#c0392b"; q.beginPath(); q.arc(0, 0, 6.35, 0, 6.3); q.fill();
      fx.numbers(q, function (n) { var c = on[NUM.indexOf(n)]; return c >= 2 ? ["#1a0d02", "#ffb02e"] : [c === 1 ? "#7fe3ff" : "#93a4b3", null]; });
    }, layer); old = false;
  }
  function draw(dt) {
    if (old || !layer) redraw(); var W = fx.W, H = fx.H, sum = on.reduce(function (a, b) { return a + b; }, 0) / 40, v = fx.view;
    var b = g.createRadialGradient(v.x, v.y, v.r * .7, v.x, v.y, Math.max(W, H) * .8); b.addColorStop(0, "rgba(" + Math.round(30 + 150 * sum) + "," + Math.round(70 + 40 * sum) + ",60,.75)"); b.addColorStop(.45, "#0c1420"); b.addColorStop(1, "#06090e"); g.fillStyle = b; g.fillRect(-20, -20, W + 40, H + 40);
    fx.on(function () {
      fx.put(layer);
      g.globalCompositeOperation = "lighter"; g.beginPath(); NUM.forEach(function (n, k) { if (on[k] >= 2) fx.wedge(g, n, 17, 161); }); g.fillStyle = "rgba(255,150,40," + (.1 + .09 * Math.sin(fx.T * 6)) + ")"; g.fill();
      flash.forEach(function (f, k) { if (!f) return; var a = 1 - (fx.T - f.t) / f.m; if (a <= 0) { flash[k] = null; return; } g.globalAlpha = a; g.fillStyle = f.c; g.beginPath(); fx.wedge(g, NUM[k], 16, 170); g.fill(); g.globalAlpha = 1; });
      g.globalCompositeOperation = "source-over";
      if (Math.random() < dt * 3.5 && !FX.calm) { var hot = NUM.filter(function (n, k) { return on[k] >= 2; }); if (hot.length) { var n = hot[Math.floor(Math.random() * hot.length)], a = NUM.indexOf(n) * Math.PI / 10; fx.arc([a - .1, fx.rnd(115, 150)], [a + .1, fx.rnd(115, 150)], "#ff9a3d"); } }
      if (fx.T > fx.busy) fx.marks(st.turn, HEX[st.cur % 4]); fx.effects();
      if (combo && fx.T - combo.t < 1.9) { var p = fx.T - combo.t, z = 1 + .35 * Math.max(0, 1 - p * 7); g.globalAlpha = p > 1.4 ? (1.9 - p) / .5 : 1;
        fx.text(combo.n + (combo.n === 1 ? " explosion" : " explosions"), 0, -16, Math.min(34, 15 + combo.n * 1.5) * z, HOT[Math.min(6, Math.floor(combo.n / 2) + 1)]); fx.text("+" + combo.pts, 0, 16, Math.min(40, 20 + combo.n) * z, "#ffffff"); g.globalAlpha = 1; }
      fx.words(); });
  }
  function charge(k, a) { on[k] += a; old = true; }
  function shoot(d, spot, t0, c) {            // animates one dart, returns when it is over
    var p = fx.spot(d.label, spot), t = t0 + fx.FLY, miss = !d.add.length, i = 0; fx.dart(p[0], p[1], t0, c);
    if (miss) { fx.later(t, function () { fx.say(p[0], p[1] - 14, "Miss", "#c5d3df"); }); return t + .5; }
    fx.later(t, function () {
      Sound.play("chain_charge"); fx.sparks(p[0], p[1], 26, 90, ["#7fe3ff", "#ffffff", "#38bdf8"]); fx.wave(p[0], p[1], 45, "#7fe3ff");
      d.add.forEach(function (a) { var k = NUM.indexOf(a[0]); charge(k, a[1]); flash[k] = {t: fx.T, m: .4, c: "rgba(120,225,255,.5)"}; if (d.add.length > 1) { var q = k * Math.PI / 10; fx.arc([q, 12], [q, 120], "#7fe3ff"); } });
      if (!d.waves.length) fx.say(p[0], p[1] - 16, d.add.length > 1 ? d.add.length + " numbers charged" : "+" + d.add[0][1] + " charge", "#a5ecff"); });
    t += .38; var count = 0, pts = 0;
    d.waves.forEach(function (w, wi) {
      fx.later(t, function () {
        w.forEach(function (n) {
          var k = NUM.indexOf(n), a = k * Math.PI / 10, q = fx.pt(n, 120), few = 1 / Math.sqrt(w.length); count++; pts += 10 * Math.min(10, count); var c = HOT[Math.min(6, Math.floor(count / 2))];
          on[k] -= st.special.full; on[(k + 19) % 20]++; on[(k + 1) % 20]++; flash[k] = {t: fx.T, m: .4, c: "rgba(255,196,96,.85)"}; fx.fireball(q[0], q[1], Math.max(.3, .62 * few));
          fx.sparks(q[0], q[1], 20 * few, 150, ["#fff", c, "#ffb02e", "#ff5e3a"]); fx.wave(q[0], q[1], 70, c, 4); fx.arc([a, 120], [a - .314, 120], c); fx.arc([a, 120], [a + .314, 120], c); });
        old = true; combo = {n: count, pts: pts, t: fx.T}; fx.quake(Math.min(1.4, .35 + count * .08)); Sound.play("chain_boom", Math.min(1, .7 + wi * .05), Math.min(1.7, .9 + wi * .05)); });
      t += Math.max(.12, .27 - wi * .02); });
    return t + (d.waves.length ? .7 : .35);
  }
  function apply(c, d) { d.add.forEach(function (a) { c[NUM.indexOf(a[0])] += a[1]; }); d.waves.forEach(function (w) { w.forEach(function (n) { c[NUM.indexOf(n)] -= st.special.full; }); w.forEach(function (n) { var k = NUM.indexOf(n); c[(k + 19) % 20]++; c[(k + 1) % 20]++; }); }); }

  return {
    rule: "Fill the numbers and set off long chains", ownBoard: true,
    mount: function (el, s) {
      el.innerHTML = '<div class="bhud"></div><div class="bhelp"><span class="k0"></span>empty<span class="k1"></span>1 of 3<span class="k2"></span>2 of 3: one more and it explodes</div>'; hud = el.firstChild; st = s; on = s.special.charge.slice(); flash = []; combo = null; key = "";
      fx.start(el, {place: function (W, H) { return W > H ? {x: W / 2, y: H * .485, r: Math.min(H * .46, W * .48)} : {x: W / 2, y: H / 2, r: Math.min(W * .485, H * .43)}; }, resize: resize, draw: draw});
    },
    unmount: function () { fx.stop(); st = null; },
    update: function (s, fresh) {
      st = s; var x = s.special, c = s.finished || x.round === x.rounds ? "Last round" : "Round " + x.round + " of " + x.rounds, turn = s.game_id + x.start.join("") + s.cur;
      hud.innerHTML = "<b>" + c + "</b>";
      if (fresh.length) {
        if (fx.T >= fx.busy) { on = x.start.slice(); for (var i = 0; i < fresh[0]; i++) if (x.darts[i]) apply(on, x.darts[i]); old = true; }
        var t = Math.max(fx.T + .05, fx.busy); fresh.forEach(function (i) { if (x.darts[i]) t = shoot(x.darts[i], s.turn[i], t, HEX[s.cur % 4]); }); fx.busy = t;
        fx.later(t, function () { if (st === s) { on = st.special.charge.slice(); old = true; } });
      } else {
        var wait = fx.T < fx.busy ? fx.busy + .02 : fx.T, isNew = key && turn !== key && !s.turn.length && !document.hidden;
        fx.later(wait, function () { if (!st) return; if (st === s) { on = st.special.charge.slice(); old = true; }
          if (isNew) st.special.surged.forEach(function (n) { var k = NUM.indexOf(n), p = fx.pt(n, 90); flash[k] = {t: fx.T, m: .8, c: "rgba(120,225,255,.6)"}; fx.sparks(p[0], p[1], 9, 50, ["#7fe3ff", "#fff"]); }); });
      }
      key = turn;
    },
    side: function (s) { return fx.players(s, function (i) { var q = s.special.players[i]; return [D.fmt(q.pts), q.best ? "longest chain " + q.best : ""]; }); },
    slot: function (s, i) { var d = s.special.darts[i]; return !d ? "" : d.pts ? '<b class="yes">+' + d.pts + "</b>" : d.add.length ? "charged" : "–"; },
    sum: function (s) { return '<div class="sum"><span>This turn</span><b class="num">+' + s.special.darts.reduce(function (a, d) { return a + d.pts; }, 0) + "</b></div>"; }
  };
};
