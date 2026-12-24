// Cheers (the rules are in dartcounter/cheers.py): a dartboard, and a glass that fills up until somebody has to drink it.
window.PARTY = window.PARTY || {};
window.PARTY.cheers = function (D) {
  "use strict";
  var NUM = D.NUM, HEX = D.HEX, fx = BoardFX(D), g, st = null, board = null, box = null, level = 0, wave = 0, shown = "", bubbles = [], foam = [];

  function paint() {
    return fx.board(function (q) {
      fx.ring(q);
      NUM.forEach(function (n, i) { [[16, 98, 0], [98, 108, 1], [108, 161, 0], [161, 170.5, 1]].forEach(function (b) { q.beginPath(); fx.wedge(q, n, b[0], b[1], .002); q.fillStyle = b[2] ? (i % 2 ? "#1f9a58" : "#d23f34") : i % 2 ? "#ead9b4" : "#20252c"; q.fill(); }); });
      q.fillStyle = "#1f9a58"; q.beginPath(); q.arc(0, 0, 16, 0, 6.3); q.fill(); q.fillStyle = "#d23f34"; q.beginPath(); q.arc(0, 0, 6.4, 0, 6.3); q.fill();
      fx.grain(q, 171, 40); q.strokeStyle = "rgba(205,214,222,.8)"; q.lineWidth = .9; [6.4, 16, 98, 108, 161, 170.5].forEach(function (r) { q.beginPath(); q.arc(0, 0, r, 0, 6.3); q.stroke(); });
      NUM.forEach(function (n, i) { var a = (i * 18 + 9) * Math.PI / 180; q.beginPath(); q.moveTo(16 * Math.sin(a), -16 * Math.cos(a)); q.lineTo(170.5 * Math.sin(a), -170.5 * Math.cos(a)); q.stroke(); });
      fx.numbers(q, function () { return ["#f6e7c6", null, null]; });
    });
  }
  // ---- the glass, in units: 100 wide at the top, 150 high, the bottom at y = 0
  function side(y) { return 38 + 12 * (y / 150); }                 // half its width at height y
  function shape(q, y1, y2, inset) { q.beginPath(); q.moveTo(-side(y1) + inset, -y1); q.lineTo(-side(y2) + inset, -y2); q.lineTo(side(y2) - inset, -y2); q.lineTo(side(y1) - inset, -y1); q.closePath(); }
  function fullness(x) {                                          // how full the glass should be now, 0 .. 1
    if (x.state === "drink") return 0; return x.glass / x.full; }
  function top(p) { return 10 + 112 * p; }
  function glass(dt) {
    var x = st.special, want = fullness(x), u = box.u, k = Math.min(1, dt * (want < level ? 1.9 : 2.6)); level += (want - level) * k; if (Math.abs(want - level) < .002) level = want;
    wave += dt; var h = top(level), move = Math.min(1, Math.abs(want - level) * 6), i, f = 12 * Math.min(1, level * 4);
    g.save(); g.translate(box.x, box.y); g.scale(u, u);
    g.fillStyle = "rgba(0,0,0,.45)"; g.beginPath(); g.ellipse(4, 3, 50, 8, 0, 0, 6.3); g.fill();                          // its shadow
    g.lineWidth = 9; g.strokeStyle = "rgba(214,232,244,.36)"; g.lineCap = "round"; g.beginPath(); g.moveTo(47, -118); g.bezierCurveTo(88, -122, 86, -34, 41, -36); g.stroke(); g.lineWidth = 2.5; g.strokeStyle = "rgba(255,255,255,.4)"; g.beginPath(); g.moveTo(49, -121.5); g.bezierCurveTo(93, -126, 91, -30, 42, -32); g.stroke();      // the handle
    shape(g, 0, 150, 0); g.fillStyle = "rgba(200,224,240,.12)"; g.fill();
    if (level > .004) {                                            // the beer
      g.save(); shape(g, 7, 147, 4); g.clip(); var c = g.createLinearGradient(-50, 0, 50, 0); c.addColorStop(0, "#b8690c"); c.addColorStop(.28, "#f2a51d"); c.addColorStop(.6, "#ffc23a"); c.addColorStop(1, "#c67a10"); g.fillStyle = c;
      g.beginPath(); g.moveTo(-60, 0); for (i = -60; i <= 60; i += 10) g.lineTo(i, -h - Math.sin(i * .09 + wave * 3) * (.7 + 3 * move)); g.lineTo(60, 0); g.fill();
      g.fillStyle = "rgba(255,240,190,.65)"; bubbles.forEach(function (b) { if (!FX.calm) b.y += dt * b.v; if (b.y > h) { b.y = 8; b.x = fx.rnd(-36, 36); } g.beginPath(); g.arc(b.x + Math.sin(b.y * .15 + b.v) * 1.2, -b.y, b.r, 0, 6.3); g.fill(); });
      if (f > 1) { g.fillStyle = "#fff6e0"; g.fillRect(-60, -h - f * .55, 120, f); foam.forEach(function (b) { g.beginPath(); g.arc(b.x, -h - f * .5 + b.y * f / 12, b.r * f / 12, 0, 6.3); g.fill(); }); g.fillStyle = "rgba(214,170,96,.35)"; g.fillRect(-60, -h + f * .3, 120, 2); }
      g.restore();
    }
    g.lineCap = "round"; for (i = 1; i <= x.full; i++) { var y = top(i / x.full); g.lineWidth = 1.6; g.strokeStyle = "rgba(255,255,255,.55)"; g.beginPath(); g.moveTo(-side(y) + 5, -y); g.lineTo(-side(y) + 14, -y); g.stroke(); }      // a line per sip
    g.lineWidth = 3; g.strokeStyle = "rgba(226,240,250,.75)"; shape(g, 0, 150, 0); g.stroke(); g.lineWidth = 7; g.strokeStyle = "rgba(226,240,250,.5)"; g.beginPath(); g.moveTo(-36, -3); g.lineTo(36, -3); g.stroke();
    g.fillStyle = "rgba(255,255,255,.2)"; g.beginPath(); g.moveTo(-33, -14); g.lineTo(-40, -138); g.lineTo(-32, -138); g.lineTo(-27, -14); g.fill();
    if (!st.finished) { var n = x.glass; fx.text(n, 2, -66, 50, "#fff"); fx.text(n === 1 ? "sip" : "sips", 2, -32, 19, "#fff"); }
    g.restore();
  }
  function draw(dt) {
    var W = fx.W, H = fx.H, v = fx.view, b = g.createRadialGradient(W * .3, H * .35, 0, W * .4, H * .5, Math.max(W, H) * .85); b.addColorStop(0, "#5a3413"); b.addColorStop(.55, "#2a1809"); b.addColorStop(1, "#0d0805"); g.fillStyle = b; g.fillRect(-20, -20, W + 40, H + 40);
    if (!st || !board) return;
    fx.on(function () { fx.put(board); if (fx.T > fx.busy) fx.marks(st.turn, HEX[st.cur % 4]); fx.effects(); fx.words(); });
    glass(dt);
  }
  function resize() { g = fx.g; board = paint(); }
  function names(s, to) { return to.map(function (j) { return s.players[j].name; }).join(" and "); }
  function shoot(i, d, t1, c) {
    var s = st, v = s.special.darts[i], p = fx.spot(d.label, d), t = t1 + fx.FLY; fx.dart(p[0], p[1], t1, c);
    fx.later(t, function () {
      if (!v.sips) { fx.say(p[0], p[1] - 14, String(v.pts), "#ffffff", 17); return; }
      var who = v.to.length > 1 ? "Everyone else drinks " : names(s, v.to) + " drinks ";
      fx.sparks(p[0], p[1], 26 + 14 * v.sips, 130, ["#ffc23a", "#fff6e0", "#f2a51d"], {size: 1.3, grav: 150, up: 40}); fx.wave(p[0], p[1], 60, "#ffc23a", 3); fx.say(p[0] * .7, p[1] - 14, who + v.sips, "#ffd98a", 17, .6);
    });
    return t + .45;
  }
  function card(s) {
    var x = s.special, up = x.way === "higher", n = s.turn.length, name = D.esc(s.players[s.cur].name), t = "";
    if (x.state === "drink") t = '<p class="drink">' + (up ? "Too low! " : "Too high! ") + name + " drinks the glass</p>";
    else if (x.state === "safe") t = '<p class="safe">' + (n < 3 ? "Safe! Make it harder for the next" : x.glass < x.full ? "Safe! One more sip in the glass" : "Safe! The glass is full") + "</p>";
    else t = "<p>" + (n ? (up ? x.target + 1 - x.total + " more to go" : "Now at " + x.total) : up ? "" : "A miss counts as " + x.miss) + "</p>";
    return "<small>Score <span class=" + (up ? '"up">higher ▲' : '"down">lower ▼') + "</span> than</small><b class=num>" + x.target + "</b>" + t;
  }

  return {
    rule: "Beat the score or drink", ownBoard: true,
    mount: function (el, s) {
      el.innerHTML = '<div class="bhud"></div><div class="ccard"></div>'; st = s; board = null; shown = ""; level = fullness(s.special); bubbles = []; foam = [];
      for (var i = 0; i < 16; i++) bubbles.push({x: fx.rnd(-36, 36), y: fx.rnd(8, 120), v: fx.rnd(9, 26), r: fx.rnd(.7, 1.9)}); for (i = -50; i <= 50; i += 8) foam.push({x: i + fx.rnd(-2, 2), y: fx.rnd(-2, 2), r: fx.rnd(4.5, 7.5)});
      fx.start(el, {place: function (W, H) { if (fx.wide()) { var r = Math.min(H * .45, W * .31); box = {x: W * .175, y: H * .93, u: Math.min(H * .5 / 158, W * .27 / 130)}; return {x: W - r - W * .015, y: H / 2, r: r}; }
        var q = Math.min(W * .47, (H - W * .5) / 2); box = {x: W * .19, y: W * .5, u: W * .0024}; return {x: W / 2, y: H - q - W * .02, r: q}; }, resize: resize, draw: draw});
    },
    unmount: function () { fx.stop(); st = null; },
    update: function (s, fresh) {
      var x = s.special, el = document.querySelector(".party.cheers"), was = shown; st = s; if (!el) return;
      el.querySelector(".bhud").innerHTML = "<b>" + (s.finished || x.round === x.rounds ? "Last round" : "Round " + x.round + " of " + x.rounds) + "</b>"; el.querySelector(".ccard").innerHTML = card(s);
      shown = s.game_id + "/" + x.round + "/" + s.cur + "/" + x.state;
      if (was && was !== shown && x.state === "drink" && !s.finished && !document.hidden) Sound.play("ship_splash");      // the glass has to be emptied
      if (fresh.length) { var t = Math.max(fx.T + .05, fx.busy); fresh.forEach(function (i) { if (s.turn[i] && x.darts[i]) t = shoot(i, s.turn[i], t, HEX[s.cur % 4]); }); fx.busy = t; }
    },
    side: function (s) { return fx.players(s, function (i) { var q = s.special.players[i], n = q.sips; return [n + ' <small class="osmall">' + (n === 1 ? "sip" : "sips") + "</small>", q.more ? "+" + q.more + " now" : ""]; }); },
    slot: function (s, i) { var v = s.special.darts[i]; return !v ? "" : v.sips ? (v.to.length === 1 ? D.esc(names(s, v.to)) : "The others") + " +" + v.sips : "–"; },
    sum: function (s) { return '<div class="sum"><span>This turn</span><b class="num">' + s.special.total + "</b></div>"; }
  };
};
