// Chaos Cards (the rules are in dartcounter/chaos.py): a normal dartboard, and a card per round that changes it.
window.PARTY = window.PARTY || {};
window.PARTY.chaos = function (D) {
  "use strict";
  var NUM = D.NUM, HEX = D.HEX, fx = BoardFX(D), g, st = null, wide = true, plain = null, board = null, face = null, backSide = null, id = "", shown = "", t0 = -9, room = null;
  var TINT = {hand: "#c084fc", upside: "#38bdf8", mirror: "#67e8f9", thief: "#94a3b8", lowest: "#a3e635", highest: "#fbbf24", swap: "#fb923c", small: "#f472b6", rings: "#4ade80", singles: "#60a5fa", bull: "#fb5e5e", one: "#fde047", even: "#2dd4bf", growing: "#ff7a3d"};

  function counts(c, n, ring) { return c === "rings" ? ring : c === "singles" ? !ring : c === "bull" ? false : c !== "even" || n % 2 === 0; }
  function paint(c, map) {                    // the board; fields that a card makes worthless are dark
    return fx.board(function (q) {
      fx.ring(q);
      NUM.forEach(function (n, i) { [[16, 98, 0], [98, 108, 1], [108, 161, 0], [161, 170.5, 1]].forEach(function (b) {
        q.beginPath(); fx.wedge(q, n, b[0], b[1], .002); q.fillStyle = b[2] ? (i % 2 ? "#1f9a58" : "#d23f34") : i % 2 ? "#ead9b4" : "#20252c"; q.fill();
        if (c && !counts(c, n, b[2] > 0)) { q.fillStyle = "rgba(8,12,18," + (c === "bull" ? .45 : .72) + ")"; q.fill(); } }); });
      q.fillStyle = "#1f9a58"; q.beginPath(); q.arc(0, 0, 16, 0, 6.3); q.fill(); q.fillStyle = "#d23f34"; q.beginPath(); q.arc(0, 0, 6.4, 0, 6.3); q.fill(); if (c === "singles") { q.fillStyle = "rgba(8,12,18,.72)"; q.beginPath(); q.arc(0, 0, 16, 0, 6.3); q.fill(); }
      fx.grain(q, 171, 40); q.strokeStyle = "rgba(205,214,222,.8)"; q.lineWidth = .9; [6.4, 16, 98, 108, 161, 170.5].forEach(function (r) { q.beginPath(); q.arc(0, 0, r, 0, 6.3); q.stroke(); });
      NUM.forEach(function (n, i) { var a = (i * 18 + 9) * Math.PI / 180; q.beginPath(); q.moveTo(16 * Math.sin(a), -16 * Math.cos(a)); q.lineTo(170.5 * Math.sin(a), -170.5 * Math.cos(a)); q.stroke(); });
      fx.numbers(q, function (n) { return [c === "even" && n % 2 ? "#ff7a6b" : map ? TINT[c] : "#eef3f7", null, map ? map[n] : n]; });
    });
  }
  // ---- the pictures on the cards, drawn in a box from -50 to 50
  function star(q, x, y, r, k, inner) { q.beginPath(); for (var i = 0; i < 2 * k; i++) { var a = i * Math.PI / k - Math.PI / 2, d = i % 2 ? r * inner : r; if (i) q.lineTo(x + d * Math.cos(a), y + d * Math.sin(a)); else q.moveTo(x + d * Math.cos(a), y + d * Math.sin(a)); } q.closePath(); }
  function arrow(q, x1, y1, x2, y2, w) { var a = Math.atan2(y2 - y1, x2 - x1), l = Math.hypot(x2 - x1, y2 - y1); q.save(); q.translate(x1, y1); q.rotate(a); q.beginPath(); q.moveTo(0, -w); q.lineTo(l - 2.6 * w, -w); q.lineTo(l - 2.6 * w, -2.5 * w); q.lineTo(l, 0); q.lineTo(l - 2.6 * w, 2.5 * w); q.lineTo(l - 2.6 * w, w); q.lineTo(0, w); q.closePath(); q.fill(); q.restore(); }
  function mini(q, r) { q.lineWidth = 3; [1, .62].forEach(function (k) { q.beginPath(); q.arc(0, 0, r * k, 0, 6.3); q.stroke(); }); for (var i = 0; i < 10; i++) { var a = i * Math.PI / 5 + .314; q.beginPath(); q.moveTo(r * .2 * Math.cos(a), r * .2 * Math.sin(a)); q.lineTo(r * Math.cos(a), r * Math.sin(a)); q.stroke(); } q.beginPath(); q.arc(0, 0, r * .16, 0, 6.3); q.fill(); }
  function word(q, s, x, y, z) { q.font = "900 " + z + 'px "Segoe UI", sans-serif'; q.textAlign = "center"; q.textBaseline = "middle"; q.fillText(s, x, y); }
  function hand(q) { q.lineCap = "round"; q.lineWidth = 12; [[-17, -8, -21, -34], [-5, -10, -6, -42], [7, -10, 9, -40], [19, -6, 23, -30]].forEach(function (f) { q.beginPath(); q.moveTo(f[0], f[1]); q.lineTo(f[2], f[3]); q.stroke(); }); q.beginPath(); q.moveTo(-18, 18); q.lineTo(-38, 0); q.stroke(); q.beginPath(); q.moveTo(-23, -12); q.lineTo(25, -10); q.quadraticCurveTo(27, 36, 2, 39); q.quadraticCurveTo(-22, 38, -23, -12); q.fill(); }
  var ART = {
    hand: function (q) { hand(q); q.fillStyle = "#10151d"; word(q, "x3", 1, 14, 24); },
    upside: function (q) { mini(q, 26); [[-1, 0], [1, 0]].forEach(function (s) { q.save(); if (s[0] > 0) q.rotate(Math.PI); q.lineWidth = 6; q.beginPath(); q.arc(0, 0, 41, Math.PI * .75, Math.PI * 1.35); q.stroke(); q.translate(41 * Math.cos(Math.PI * 1.35), 41 * Math.sin(Math.PI * 1.35)); q.rotate(Math.PI * 1.85); q.beginPath(); q.moveTo(-3, -11); q.lineTo(14, 0); q.lineTo(-3, 11); q.fill(); q.restore(); }); },
    mirror: function (q) { q.setLineDash([6, 6]); q.lineWidth = 4; q.beginPath(); q.moveTo(0, -42); q.lineTo(0, 42); q.stroke(); q.setLineDash([]); arrow(q, -8, -8, -44, -8, 5.5); arrow(q, 8, -8, 44, -8, 5.5); word(q, "R", -25, 24, 30); q.save(); q.scale(-1, 1); word(q, "R", -25, 24, 30); q.restore(); },
    thief: function (q) { q.beginPath(); q.ellipse(0, 2, 34, 38, 0, 0, 6.3); q.fill(); q.fillStyle = "#10151d"; q.beginPath(); q.moveTo(-36, -15); q.quadraticCurveTo(0, -24, 36, -15); q.quadraticCurveTo(40, 8, 17, 8); q.quadraticCurveTo(4, 6, 0, -2); q.quadraticCurveTo(-4, 6, -17, 8); q.quadraticCurveTo(-40, 8, -36, -15); q.fill(); q.fillStyle = "#fff"; [-15, 15].forEach(function (x) { q.beginPath(); q.ellipse(x, -6, 8, 5.5, 0, 0, 6.3); q.fill(); }); q.fillStyle = "#10151d"; [-12, 18].forEach(function (x) { q.beginPath(); q.arc(x, -6, 3, 0, 6.3); q.fill(); }); q.strokeStyle = "#10151d"; q.lineWidth = 4; q.lineCap = "round"; q.beginPath(); q.arc(3, 17, 11, .3, 2.3); q.stroke(); },
    lowest: function (q) { [[-32, 34], [-10, 24], [12, 14]].forEach(function (b) { q.globalAlpha = .4; q.fillRect(b[0] - 8, 36 - b[1] * 1.9, 17, b[1] * 1.9); }); q.globalAlpha = 1; q.fillRect(26, 26, 17, 10); star(q, 34, 2, 15, 5, .45); q.fill(); },
    highest: function (q) { q.beginPath(); q.moveTo(-38, 24); q.lineTo(-44, -22); q.lineTo(-20, 0); q.lineTo(0, -36); q.lineTo(20, 0); q.lineTo(44, -22); q.lineTo(38, 24); q.closePath(); q.fill(); q.fillRect(-38, 29, 76, 9); [[-44, -26], [0, -40], [44, -26]].forEach(function (p) { q.beginPath(); q.arc(p[0], p[1], 5.5, 0, 6.3); q.fill(); }); },
    swap: function (q) { arrow(q, -40, -15, 40, -15, 7); arrow(q, 40, 17, -40, 17, 7); },
    small: function (q) { word(q, "1", -20, -4, 86); word(q, "20", 25, 20, 26); },
    rings: function (q) { q.lineWidth = 9; q.beginPath(); q.arc(0, 0, 38, 0, 6.3); q.stroke(); q.beginPath(); q.arc(0, 0, 19, 0, 6.3); q.stroke(); q.beginPath(); q.arc(0, 0, 5.5, 0, 6.3); q.fill(); },
    singles: function (q) { q.lineWidth = 7; q.globalAlpha = .5; q.beginPath(); q.arc(0, 0, 36, 0, 6.3); q.stroke(); q.beginPath(); q.arc(0, 0, 18, 0, 6.3); q.stroke(); q.globalAlpha = 1; q.lineWidth = 9; q.lineCap = "round"; q.beginPath(); q.moveTo(-33, 33); q.lineTo(33, -33); q.stroke(); },
    bull: function (q) { q.lineWidth = 10; q.lineCap = "round"; [-1, 1].forEach(function (s) { q.beginPath(); q.moveTo(s * 18, -14); q.quadraticCurveTo(s * 45, -12, s * 42, -40); q.stroke(); }); q.beginPath(); q.moveTo(-24, -18); q.quadraticCurveTo(0, -28, 24, -18); q.lineTo(15, 26); q.quadraticCurveTo(0, 46, -15, 26); q.closePath(); q.fill(); q.fillStyle = "#10151d"; [-10, 10].forEach(function (x) { q.beginPath(); q.arc(x, -3, 4, 0, 6.3); q.fill(); }); [-6, 6].forEach(function (x) { q.beginPath(); q.ellipse(x, 26, 3, 2.2, 0, 0, 6.3); q.fill(); }); },
    one: function (q) { q.save(); q.rotate(-.8); q.beginPath(); q.moveTo(-46, 0); q.lineTo(-22, -2.4); q.lineTo(-22, 2.4); q.fill(); q.beginPath(); q.ellipse(-6, 0, 19, 6, 0, 0, 6.3); q.fill(); q.fillRect(8, -2, 20, 4); [-1, 1].forEach(function (s) { q.beginPath(); q.moveTo(20, 0); q.lineTo(29, s * 14); q.lineTo(47, s * 13); q.lineTo(42, 0); q.fill(); }); q.restore(); word(q, "x5", 24, 30, 28); },
    even: function (q) { word(q, "2 4", 0, -19, 42); q.globalAlpha = .5; word(q, "1 3", 0, 24, 42); q.globalAlpha = 1; q.lineWidth = 5; q.beginPath(); q.moveTo(-34, 25); q.lineTo(34, 25); q.stroke(); },
    growing: function (q) { [[-32, 11, 1], [-4, 17, 2], [31, 24, 4]].forEach(function (f) { var x = f[0], r = f[1], y = 38 - r; q.fillStyle = TINT.growing; q.beginPath(); q.moveTo(x, y - 2.5 * r); q.bezierCurveTo(x + r * .3, y - r * 1.4, x + r * 1.1, y - r * .9, x + r, y); q.arc(x, y, r, 0, Math.PI); q.bezierCurveTo(x - r, y - r * .8, x - r * .3, y - r * .9, x, y - 2.5 * r); q.fill(); q.fillStyle = "#10151d"; word(q, "x" + f[2], x, y + 1, r * 1.05); }); }
  };
  function lines(q, s, w) { var out = [], l = ""; s.split(" ").forEach(function (p) { if (l && q.measureText(l + " " + p).width > w) { out.push(l); l = p; } else l = l ? l + " " + p : p; }); out.push(l); return out; }
  function round(q, x, y, w, h, r) { q.beginPath(); q.moveTo(x + r, y); q.arcTo(x + w, y, x + w, y + h, r); q.arcTo(x + w, y + h, x, y + h, r); q.arcTo(x, y + h, x, y, r); q.arcTo(x, y, x + w, y, r); q.closePath(); }
  function card(c, twice) {                   // front of a card; wide screens: upright, phones: lying down
    var w = room.w, h = room.h, k = fx.canvas(w, h), q = k.getContext("2d"), t = TINT[c.id], u = wide ? w / 100 : h / 62;
    round(q, 1, 1, w - 2, h - 2, 6 * u); var f = q.createLinearGradient(0, 0, w * .4, h); f.addColorStop(0, "#26313e"); f.addColorStop(1, "#121a24"); q.fillStyle = f; q.fill(); q.save(); q.clip();
    var a = wide ? [w / 2, 36 * u] : [32 * u, h / 2], l = q.createRadialGradient(a[0], a[1], 0, a[0], a[1], 48 * u); l.addColorStop(0, t); l.addColorStop(1, "rgba(0,0,0,0)"); q.globalAlpha = .3; q.fillStyle = l; q.fillRect(0, 0, w, h); q.restore();
    q.lineWidth = 1.4 * u; q.strokeStyle = t; round(q, u, u, w - 2 * u, h - 2 * u, 5.4 * u); q.stroke();
    q.save(); q.translate(a[0], a[1]); q.scale(u * (wide ? .62 : .5), u * (wide ? .62 : .5)); q.fillStyle = q.strokeStyle = t; ART[c.id](q); q.restore();
    var x = wide ? w / 2 : 64 * u, room2 = wide ? w - 12 * u : w - 70 * u, z = wide ? 11.5 * u : 11 * u; q.textAlign = wide ? "center" : "left"; q.textBaseline = "alphabetic"; q.fillStyle = "#fff"; q.font = "800 " + z + 'px "Segoe UI", sans-serif'; while (q.measureText(c.name).width > room2) { z *= .95; q.font = "800 " + z + 'px "Segoe UI", sans-serif'; }
    var y = wide ? 76 * u : 15 * u; q.fillText(c.name, x, y); z = wide ? 8.5 * u : 6.7 * u; q.font = "500 " + z + 'px "Segoe UI", sans-serif'; q.fillStyle = "#c9d6e2"; lines(q, c.text, room2).forEach(function (s, i) { q.fillText(s, x, y + z * 1.7 + i * z * 1.28); });
    if (twice) { q.font = "800 " + z + 'px "Segoe UI", sans-serif'; q.fillStyle = "#ffd76a"; q.fillText(wide ? "Counts double!" : "Last round: counts double", x, h - 5 * u); }
    return k;
  }
  function cardBack() { var w = room.w, h = room.h, k = fx.canvas(w, h), q = k.getContext("2d"), u = Math.min(w, h) / 100; round(q, 1, 1, w - 2, h - 2, 6 * u); q.fillStyle = "#1a2430"; q.fill(); q.lineWidth = 2 * u; q.strokeStyle = "#ffbf1f"; round(q, 5 * u, 5 * u, w - 10 * u, h - 10 * u, 4 * u); q.stroke(); q.translate(w / 2, h / 2); q.scale(u * .6, u * .6); q.strokeStyle = q.fillStyle = "#ffbf1f"; mini(q, 38); return k; }

  function lift(k) { var c = fx.canvas(k.width + 80, k.height + 80), q = c.getContext("2d"); q.shadowColor = "rgba(0,0,0,.6)"; q.shadowBlur = 24; q.shadowOffsetY = 8; q.drawImage(k, 40, 40); return c; }      // a card with its shadow
  function make(s) {
    var x = s.special, c = x.card; if (!plain) plain = paint("", null);
    id = c.id; board = {upside: 1, mirror: 1, small: 1, rings: 1, singles: 1, even: 1, bull: 1}[id] ? paint(id, x.numbers) : plain; face = lift(card(c, x.double)); if (!backSide) backSide = lift(cardBack());
  }
  function resize() { g = fx.g; plain = backSide = null; if (st) make(st); }
  function draw() {
    var W = fx.W, H = fx.H, v = fx.view, t = fx.T - t0, c = TINT[id] || "#38bdf8", b = g.createRadialGradient(v.x, v.y, v.r * .6, v.x, v.y, Math.max(W, H) * .8); g.fillStyle = "#070b11"; g.fillRect(-20, -20, W + 40, H + 40); g.globalAlpha = .3; b.addColorStop(0, c); b.addColorStop(1, "rgba(0,0,0,0)"); g.fillStyle = b; g.fillRect(-20, -20, W + 40, H + 40); g.globalAlpha = 1;
    fx.on(function () {
      var p = fx.ease((t - 1.5) / 1.1);
      if (p >= 1 || !board || board === plain) fx.put(board || plain);
      else if (id === "upside") { g.save(); g.rotate(Math.PI * p); fx.put(plain); g.restore(); fx.put(board, Math.max(0, p * 5 - 4)); }
      else if (id === "mirror") { g.save(); g.scale(Math.abs(1 - 2 * p) < .02 ? .02 : 1 - 2 * p, 1); fx.put(plain); g.restore(); fx.put(board, Math.max(0, p * 5 - 4)); }
      else { fx.put(plain); fx.put(board, p); }
      if (id === "bull") { g.globalCompositeOperation = "lighter"; g.globalAlpha = .4 + .25 * Math.sin(fx.T * 5); var q = g.createRadialGradient(0, 0, 4, 0, 0, 46); q.addColorStop(0, "#ff6a4d"); q.addColorStop(1, "rgba(0,0,0,0)"); g.fillStyle = q; g.beginPath(); g.arc(0, 0, 46, 0, 6.3); g.fill(); g.globalAlpha = 1; g.globalCompositeOperation = "source-over"; }
      if (fx.T > fx.busy) fx.marks(st.turn, HEX[st.cur % 4]); fx.effects(); fx.words(); });
    if (!face || t < 0) return;                        // the card: turned over in the middle, then it moves to its place
    var m = fx.ease((t - 1.5) / .55), turn = Math.min(1, t / .55), z = wide ? Math.min(1.75, H * .8 / room.h) : 1.25, s = z + (1 - z) * m, cx = W / 2 + (room.x - W / 2) * m, cy = H / 2 + (room.y - H / 2) * m, sx = Math.cos(Math.PI * (1 - fx.ease(turn)));
    if (m < 1) { g.fillStyle = "rgba(4,8,13," + .6 * Math.min(1, t * 4) * (1 - m) + ")"; g.fillRect(-20, -20, W + 40, H + 40); }
    g.save(); g.translate(cx, cy - (turn < 1 ? H * .5 * Math.pow(1 - turn, 2) : 0)); g.scale(Math.max(.02, Math.abs(sx)) * s, s); g.drawImage(sx < 0 ? backSide : face, -room.w / 2 - 40, -room.h / 2 - 40); g.restore();
  }
  function shoot(i, d, t1, c) {
    var v = st.special.darts[i], p = fx.spot(d.label, d), t = t1 + fx.FLY, k = D.kindOf(d.label); fx.dart(p[0], p[1], t1, c);
    fx.later(t, function () { var big = Math.min(1, Math.abs(v) / 200), col = v < 0 ? "#ff8a7a" : v ? "#ffffff" : "#c5d3df";
      if (v) { fx.sparks(p[0], p[1], 14 + 50 * big, 80 + 120 * big, v < 0 ? ["#ff6a4d", "#a82a1e"] : [TINT[id], "#ffffff", "#ffd76a"], {size: 1 + .6 * big}); fx.wave(p[0], p[1], 30 + 60 * big, v < 0 ? "#ff6a4d" : TINT[id], 3); if (big > .6) fx.quake(big); }
      fx.say(p[0], p[1] - 14, id === "lowest" && k === "miss" ? "Miss: +" + v : v > 0 ? "+" + v : v < 0 ? "−" + -v : k === "miss" ? "Miss" : "Nothing", col, 16 + 14 * big); });
    return t + .45;
  }

  return {
    rule: "A new rule every round", ownBoard: true,
    mount: function (el, s) {
      el.innerHTML = '<div class="bhud"></div>'; st = s; id = shown = ""; t0 = -9; board = face = null;
      fx.start(el, {place: function (W, H) { wide = W > H * .95; if (wide) { var r = Math.min(H * .45, W * .355), left = W - 2 * r - W * .035, w = Math.min(left - W * .03, H * .42); room = {w: Math.round(w), h: Math.round(w * 1.42), x: left / 2 + W * .006, y: H * .52}; return {x: W - r - W * .018, y: H / 2, r: r}; }
        var h = H - W - W * .1, cw = W * .94; h = Math.max(W * .2, Math.min(W * .32, h)); room = {w: Math.round(cw), h: Math.round(h), x: W / 2, y: W * .085 + h / 2}; var q = Math.min(W * .48, (H - W * .1 - h) / 2 - W * .01); return {x: W / 2, y: H - q - W * .01, r: q}; }, resize: resize, draw: draw});
    },
    unmount: function () { fx.stop(); st = null; },
    update: function (s, fresh) {
      var x = s.special, now = s.game_id + "/" + x.round + "/" + x.card.id, isNew = now !== shown && !s.finished, late = s.turn.length > 0; st = s;
      document.querySelector(".party .bhud").innerHTML = "<b>" + (s.finished || x.round === x.rounds ? "Last round" : "Round " + x.round + " of " + x.rounds) + "</b>";
      if (now !== shown && fx.R) { make(s); }
      if (isNew) { if (!late) { t0 = Math.max(fx.busy, fx.T) + (!shown ? 1.4 : x.news ? 1.8 : .1); if (!document.hidden) fx.later(t0, function () { Sound.play("chaos_card"); }); } else t0 = -9; }
      shown = now;
      if (fresh.length) { var t = Math.max(fx.T + .05, fx.busy); if (fx.T - t0 < 2) t0 = fx.T - 2; fresh.forEach(function (i) { if (s.turn[i] && x.darts[i] != null) t = shoot(i, s.turn[i], t, HEX[s.cur % 4]); }); fx.busy = t; }
    },
    side: function (s) { return fx.players(s, function (i) { var x = s.special, q = x.players[i], tag = q.thrown == null ? "" : (q.thrown > 0 ? "+" : "") + q.thrown + " this round"; if (x.rob != null && !s.finished) tag = i === x.rob ? "being robbed" : tag; return [D.fmt(q.pts), tag]; }); },
    slot: function (s, i) { var v = s.special.darts[i]; return v == null ? "" : v > 0 ? '<b class="yes">+' + v + "</b>" : v < 0 ? "−" + -v : "–"; },
    sum: function (s) { var x = s.special; return '<div class="sum"><span>This turn</span><b class="num">' + (x.total > 0 ? "+" : "") + x.total + "</b></div>" + (x.rob != null && !s.finished ? '<div class="sum"><span>Stolen from</span><b>' + D.esc(s.players[x.rob].name) + "</b></div>" : ""); }
  };
};
