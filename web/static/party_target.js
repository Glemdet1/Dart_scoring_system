// Random Target (the rules are in dartcounter/target.py): lights race around the board and stop on what to hit.
window.PARTY = window.PARTY || {};
window.PARTY.target = function (D) {
  "use strict";
  var NUM = D.NUM, HEX = D.HEX, fx = BoardFX(D), g, st = null, dim = null, bright = null, key = "", shown = "", t0 = -9, SPIN = 1.7;
  var FILL = {green: "#1f9a58", red: "#d23f34", black: "#20252c", white: "#ead9b4"}, SHOW = {green: "#2fcf7a", red: "#ff5a4d", black: "#0b0f14"};
  var BANDS = [[16, 98, 0], [98, 108, 3], [108, 161, 0], [161, 170.5, 2]];
  function color(i, m) { return m ? (i % 2 ? "green" : "red") : i % 2 ? "white" : "black"; }

  // Is this field a target? (n = 25: the bull, m 1 outer, 2 inner)
  function wanted(x, n, i, m) {
    var t = x.target;
    if (t === "D") return m === 2; if (t === "T") return m === 3; if (t === "Bull") return n === 25;
    if (t === "Colors") { var c = n === 25 ? (m === 2 ? "red" : "green") : color(i, m); return c !== "white" && x.colors.indexOf(c) < 0; }
    return n === +t;
  }
  function paint(x) {                         // x: only the targets, without x: the whole board, dark
    return fx.board(function (q) {
      if (!x) fx.ring(q);
      NUM.forEach(function (n, i) { BANDS.forEach(function (b) {
        if (x && !wanted(x, n, i, b[2])) return;
        q.beginPath(); fx.wedge(q, n, b[0], b[1], .002); q.fillStyle = FILL[color(i, b[2])]; q.fill();
        if (x) { var c = color(i, b[2]); q.fillStyle = c === "black" ? "rgba(120,190,255,.30)" : "rgba(255,255,255,.12)"; q.fill(); } }); });
      if (!x || wanted(x, 25, 0, 1)) { q.fillStyle = FILL.green; q.beginPath(); q.arc(0, 0, 16, 0, 6.3); q.fill(); }
      if (!x || wanted(x, 25, 0, 2)) { q.fillStyle = FILL.red; q.beginPath(); q.arc(0, 0, 6.4, 0, 6.3); q.fill(); }
      if (!x) { fx.grain(q, 171, 40); q.fillStyle = "rgba(6,10,16,.7)"; q.beginPath(); q.arc(0, 0, 171, 0, 6.3); q.fill(); }
      q.strokeStyle = "rgba(205,214,222," + (x ? .0 : .5) + ")"; q.lineWidth = .8; [6.4, 16, 98, 108, 161, 170.5].forEach(function (r) { q.beginPath(); q.arc(0, 0, r, 0, 6.3); q.stroke(); });
      fx.numbers(q, function (n) { return [x ? (n === +x.target ? "#ffd23f" : "rgba(0,0,0,0)") : "#93a2b4", null, n]; });
      if (x) outline(q, x);
    });
  }
  function outline(q, x) {                    // a bright edge around the targets
    q.strokeStyle = "#ffd23f"; q.lineWidth = 2.6; q.shadowColor = "#ffb52e"; q.shadowBlur = 14;
    var t = x.target, rings = t === "D" ? [161, 170.5] : t === "T" ? [98, 108] : t === "Bull" ? [16.4] : [];
    rings.forEach(function (r) { q.beginPath(); q.arc(0, 0, r, 0, 6.3); q.stroke(); });
    if (t === "D") { q.beginPath(); q.arc(0, 0, 6.8, 0, 6.3); q.stroke(); }
    if (+t) { q.beginPath(); fx.wedge(q, +t, 16, 170.5); q.stroke(); }
    q.shadowBlur = 0;
  }
  function make() { if (!fx.R || !st) return; if (!dim) dim = paint(null); bright = paint(st.special); }
  function resize() { g = fx.g; dim = null; make(); }
  function draw() {
    var W = fx.W, H = fx.H, v = fx.view, t = fx.T - t0, spin = t < SPIN && !st.finished;
    var b = g.createRadialGradient(v.x, v.y, v.r * .5, v.x, v.y, Math.max(W, H) * .8); b.addColorStop(0, "#1b2a3a"); b.addColorStop(1, "#070b11"); g.fillStyle = b; g.fillRect(-20, -20, W + 40, H + 40);
    fx.on(function () {
      fx.put(dim);
      if (spin && t >= 0) {                   // the light runs round and gets slower; on a number it stops at that number
        var end = +st.special.target ? NUM.indexOf(+st.special.target) : 0, p = 1 - Math.pow(1 - Math.min(1, t / (SPIN - .25)), 2.6), at = 60 + end - Math.round((60 + end) * (1 - p));
        for (var k = 0; k < 4; k++) { if (at - k < 0) break; g.globalAlpha = [.95, .45, .22, .1][k]; g.fillStyle = "#ffd23f"; g.beginPath(); fx.wedge(g, NUM[(at - k) % 20], 16, 170.5); g.fill(); }
        g.globalAlpha = 1;
      } else if (bright && t >= 0) fx.put(bright, st.finished ? .5 : FX.calm ? 1 : .8 + .2 * Math.sin(fx.T * 4));
      if (fx.T > fx.busy) fx.marks(st.turn, HEX[st.cur % 4]);
      fx.effects(); fx.words();
    });
  }
  function shoot(i, d, t1, c) {
    var v = st.special.darts[i], p = fx.spot(d.label, d), t = t1 + fx.FLY; fx.dart(p[0], p[1], t1, c);
    fx.later(t, function () {
      if (v) { var big = Math.min(1, v / 100); fx.sparks(p[0], p[1], 24 + 50 * big, 110 + 100 * big, ["#ffd23f", "#ffffff", c], {size: 1.1 + .6 * big}); fx.wave(p[0], p[1], 45 + 70 * big, "#ffd23f", 3); if (v >= 50) fx.quake(.5 + big / 2); }
      fx.say(p[0], p[1] - 14, v ? "+" + v : "Missed", v ? "#ffffff" : "#c5d3df", v ? 18 + 14 * Math.min(1, v / 100) : 15); });
    return t + .45;
  }
  function card(s) {
    var x = s.special, big = +x.target ? x.target : x.target === "Colors" ? "" : D.esc(x.name), L = '<small>' + (s.finished ? "The last target" : "Hit") + "</small>";
    if (x.colors) L += '<div class="tcol">' + ["green", "black", "red"].map(function (c) { var ok = x.colors.indexOf(c) >= 0;
      return '<span class="' + (ok ? "ok" : "") + '" style="--k:' + SHOW[c] + '"><i>' + (ok ? "✓" : "") + "</i>" + c.charAt(0).toUpperCase() + c.slice(1) + "</span>"; }).join("") + "</div>";
    else L += '<b class="' + (+x.target ? "n" : "") + '">' + big + "</b>";
    return L + "<p>" + D.esc(x.text) + (x.colors ? "" : ". All three darts: 50 extra") + "</p>";
  }

  return {
    rule: "Hit what the board picks", ownBoard: true,
    mount: function (el, s) {
      el.innerHTML = '<div class="bhud"></div><div class="tcard"></div>'; st = s; key = shown = ""; t0 = -9; dim = bright = null;
      fx.start(el, {place: function (W, H) { if (fx.wide()) { var r = Math.min(H * .45, W * .355); return {x: W - r - W * .018, y: H / 2, r: r}; }
        var q = Math.min(W * .47, (H - W * .42) / 2); return {x: W / 2, y: H - q - W * .02, r: q}; }, resize: resize, draw: draw});
    },
    unmount: function () { fx.stop(); st = null; },
    update: function (s, fresh) {
      var x = s.special, now = s.game_id + "/" + x.round + "/" + x.target, k = now + (x.colors || ""), isNew = now !== shown && !s.finished, box = document.querySelector(".party.target"); st = s; if (!box) return;
      box.querySelector(".bhud").innerHTML = "<b>" + (s.finished || x.round === x.rounds ? "Last round" : "Round " + x.round + " of " + x.rounds) + "</b>";
      if (isNew) t0 = s.turn.length ? -9 : Math.max(fx.busy, fx.T) + (shown ? .2 : .6);
      if (isNew && !s.turn.length && !document.hidden) fx.later(t0 + SPIN, function () { Sound.play("hot"); if (st && !st.finished) fx.wave(0, 0, 200, "#ffd23f", 6, .7); });
      var el = box.querySelector(".tcard"), h = card(s); el.innerHTML = h;
      if (isNew && !s.turn.length) { el.classList.remove("in"); void el.offsetWidth; el.style.setProperty("--w", Math.max(0, t0 + SPIN - .1 - fx.T) + "s"); el.classList.add("in"); }
      if (fresh.length) { if (fx.T - t0 < SPIN) t0 = fx.T - SPIN; el.classList.remove("in"); var t = Math.max(fx.T + .05, fx.busy); fresh.forEach(function (i) { if (s.turn[i] && x.darts[i] != null) t = shoot(i, s.turn[i], t, HEX[s.cur % 4]); }); fx.busy = t; }
      if (k !== key) { key = k; make(); }
      shown = now;
    },
    side: function (s) { return fx.players(s, function (i) { var q = s.special.players[i]; return [D.fmt(q.pts), q.last == null ? "" : "+" + q.last + " last turn"]; }); },
    slot: function (s, i) { var v = s.special.darts[i]; return v ? '<b class="yes">+' + v + "</b>" : "–"; },
    sum: function (s) { return '<div class="sum"><span>This turn</span><b class="num">+' + s.special.total + "</b></div>"; }
  };
};
