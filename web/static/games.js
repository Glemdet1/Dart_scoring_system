// The screens of the games in modes.py: Overload and the training games. `D` holds the scoreboard's helpers.
window.Games = function (D) {
  "use strict";
  var esc = D.esc, HEX = D.HEX, COLORS = D.COLORS, NUM = D.NUM, $ = function (i) { return document.getElementById(i); };
  var RAR = {common: "#7dd3fc", rare: "#c084fc", epic: "#fbbf24"};
  var shown = [], rollRaf = 0, first = true;
  var PARTY = {}, party = null, partyId = null, tKey = null, tDarts = [];     // the party games in party_*.js

  // Which darts of the turn are new (or corrected) since the last drawing: their places, e.g. [1]
  function freshDarts(s) {
    // (the last dart ends the game at once: its turn is then already in the history)
    var key = s.game_id + "/" + (s.players.reduce(function (n, p) { return n + p.turns; }, 0) - (s.finished ? 1 : 0));
    var old = key === tKey ? tDarts : [], now = s.turn.map(function (d) { return d.label; }), out = [];
    now.forEach(function (l, i) { if (old[i] !== l) out.push(i); });
    tKey = key; tDarts = now;
    return first ? [] : out;
  }

  function fmt(n) { return Number(n).toLocaleString("en-US"); }
  function short(n) { return n >= 1e7 ? (n / 1e6).toFixed(1) + "M" : fmt(n); }
  function heatOf(mult) { return mult < 2 ? 0 : mult < 3.5 ? 1 : mult < 5.5 ? 2 : mult < 8 ? 3 : 4; }

  // ---- drawing on the board
  function wedge(n, r1, r2) { var a = NUM.indexOf(n) * 18; return D.arc(r1, r2, a - 9, a + 9); }
  function overlay(s) {                    // what lights up on the big board
    var x = s.special, m = "";
    if (!x || s.finished) return m;
    if (x.kind === "overload") {
      if (!x.darts.length && x.offer.length === 3) {
        var from = {left: 243, right: -9, bottom: 117}, len = {left: 108, right: 126, bottom: 126};
        x.offer.forEach(function (o) { m += '<path class="zone" d="' + D.arc(194, 203, from[o.zone] + 1, from[o.zone] + len[o.zone] - 1) + '" fill="' + RAR[o.rarity] + '"/>'; });
      }
      x.hot.forEach(function (n) { m += '<path class="hot' + (n === x.hot_main ? "" : " near") + '" d="' + wedge(n, 16, 170) + '"/>'; });
    } else if (x.kind === "clock" || x.kind === "doubles") {
      var t = x.players[s.cur].target;
      if (t) m = aimPath(t, "aim");
    }
    return m;
  }

  // ---- Overload
  function card(o, x) {
    var got = x.picked && x.picked.indexOf(o.id) >= 0, gone = x.picked && !got;
    return '<div class="pcard ' + o.zone + (got ? " got" : "") + (gone ? " gone" : "") + '" data-p="' + o.id + '" style="--r:' + RAR[o.rarity] + '">' +
      '<b>' + esc(o.name) + "</b><span>" + esc(o.text) + "</span></div>";
  }
  function stage(s) {
    var x = s.special;
    if (s.finished) return highscores(s);
    var L = '<div class="ostage"><div class="otop"><span class="oround">Round ' + x.round + '<small> of ' + x.rounds + "</small></span>" +
      (x.last_round ? '<span class="olast">Last round – everything x2</span>' : "") +
      '<span class="ohot">Hot number <b>' + x.hot_main + "</b></span></div>";
    x.offer.forEach(function (o) { L += card(o, x); });
    return L + '<div class="oboard" id="oboard">' + D.boardSvg(s.turn, s.cur, null, overlay(s)) + "</div></div>";
  }
  function highscores(s) { return '<div class="ostage hs"><h2>Top 10</h2>' + (s.leaderboard ? D.boards.table(s.leaderboard, s.game_id) : "") + "</div>"; }
  function side(s) {                       // players: score, combo, power-ups
    var x = s.special;
    return '<div class="opl n' + s.players.length + '">' + s.players.map(function (p, i) {
      var q = x.players[i], h = heatOf(q.mult);
      return '<div class="opp' + (p.active ? " active" : "") + ' h' + h + '" style="--c:' + COLORS[i] + '"><div class="orow"><span class="oname">' + esc(p.name) +
        (q.leader && s.players.length > 1 ? ' <em>leading</em>' : "") + '</span><span class="ocombo">x' + (+q.mult.toFixed(2)) + "</span></div>" +
        '<div class="oscore num" data-pl="' + i + '">' + short(shown[i] == null ? q.score : shown[i]) + "</div>" +
        '<div class="operks">' + (q.perks.map(function (k) {
          return '<span title="' + esc(k.text) + '" style="--r:' + RAR[k.rarity] + '">' + esc(k.name) + (k.level > 1 ? " " + k.level : "") + "</span>"; }).join("") ||
          '<span class="none">No power-ups yet</span>') + "</div></div>";
    }).join("") + "</div>";
  }
  function roll(s) {                       // the scores count up fast
    var goal = s.special.players.map(function (p) { return p.score; }), from = goal.map(function (g, i) { return shown[i] == null || first ? g : shown[i]; });
    var t0 = performance.now();
    cancelAnimationFrame(rollRaf);
    (function tick() {
      var p = Math.min(1, (performance.now() - t0) / 900), e = 1 - Math.pow(1 - p, 3), go = false;
      goal.forEach(function (g, i) {
        shown[i] = p < 1 ? Math.round(from[i] + (g - from[i]) * e) : g;
        var el = document.querySelector('.oscore[data-pl="' + i + '"]');
        if (el) { el.textContent = short(shown[i]); el.classList.toggle("up", p < 1 && g > from[i]); }
        if (g !== from[i]) go = true;
      });
      if (go && p < 1) rollRaf = requestAnimationFrame(tick);
    })();
  }
  function where(d) {                      // the screen position of a dart on the big board
    var svg = document.querySelector("#oboard svg") || document.querySelector("#boardbox svg");
    if (!svg) return [innerWidth / 2, innerHeight / 2];
    var r = svg.getBoundingClientRect(), k = Math.min(r.width, r.height) / 410;
    var x = d.x == null ? 0 : Math.max(-200, Math.min(200, d.x)), y = d.x == null ? 185 : Math.max(-200, Math.min(200, d.y));
    return [r.left + r.width / 2 + x * k, r.top + r.height / 2 + y * k];
  }
  function kindOf(l) { return l === "Miss" ? "miss" : l === "25" || l === "Bull 50" ? "bull" : l.charAt(0) === "T" ? "treble" : l.charAt(0) === "D" ? "double" : "single"; }

  // The hotter the combo, the higher real lava rises behind the whole page
  var pool = null;
  function lavaHeat(h) {
    if (!pool) { if (!h) return; pool = Lava(document.querySelector("#heat canvas")); }
    pool.level = [0, .13, .26, .42, .6][h] * (FX.calm ? .5 : 1); pool.heat = h / 4; pool.calm = FX.calm;
    if (h) { clearTimeout(pool.off); pool.off = 0; pool.start(); } else if (!pool.off) pool.off = setTimeout(function () { pool.stop(); pool.off = 0; }, 4000);
  }

  function effects(s, fresh) {
    var x = s.special;
    fresh.forEach(function (i) {
      var d = x.darts[i]; if (!d) return;
      var p = where(s.turn[i]), k = kindOf(d.label);
      FX.hit(p[0], p[1], {kind: k, color: HEX[s.cur % 4], points: k === "miss" ? "Miss" : "+" + fmt(d.pts), big: Math.min(1, Math.log(Math.max(1, d.pts / 300)) / Math.LN10 / 3),
        hot: d.hot, jackpot: d.jackpot, tags: d.tags.filter(function (t) { return !/^JACKPOT/.test(t); })});
      if (d.jackpot || d.hot) Sound.play(d.jackpot ? "jackpot" : "hot");       // (no sound for ordinary hits: the user's wish)
      if (d.got.length) setTimeout(function () {
        d.got.forEach(function (id) { var el = document.querySelector('.pcard[data-p="' + id + '"]'); if (!el) return;
          var r = el.getBoundingClientRect(); FX.power(r.left + r.width / 2, r.top + r.height / 2, getComputedStyle(el).getPropertyValue("--r").trim()); });
        Sound.play("power");
      }, 550);
    });
    var h = s.finished ? 0 : heatOf(x.players[s.cur].mult);
    FX.heat(h); document.body.setAttribute("data-heat", h); lavaHeat(h);
  }

  // ---- training
  function training(s) {
    var x = s.special, L = '<div class="cards n' + s.players.length + '">';
    s.players.forEach(function (p, i) {
      var q = x.players[i], big, sub, bar, won = s.winners.indexOf(i) >= 0, tag = won ? "Done" : p.active ? "Throwing" : "";
      if (x.kind === "practice") {
        big = !p.active ? q.left : x.result === "won" ? "✓" : x.result ? "✗" : q.left;
        sub = !p.active ? "Finish " + x.finish : x.result === "won" ? "Finished with " + q.used + (q.used === 1 ? " dart" : " darts") : x.result === "out" || (x.result === "bust" && !x.rest) ? "Out of darts, back to " + x.finish :
          x.result === "bust" ? "Bust, " + x.rest + " darts left" : "Dart " + (q.used + 1) + " of " + x.darts;
        bar = [q.won, Math.max(1, q.tries), q.won + " of " + q.tries + " finished" + (q.tries ? " · " + Math.round(100 * q.won / q.tries) + "%" : "") +
          (q.streak > 1 ? " · " + q.streak + " in a row" : "") + (q.best ? " · best " + q.best + (q.best === 1 ? " dart" : " darts") : "")];
      } else if (x.kind === "finish") {
        big = p.active ? (x.result === "won" ? "✓" : x.result === "bust" ? "✗" : x.left) : q.won;
        sub = p.active ? (x.result === "won" ? "Finished!" : x.result === "bust" ? "No finish" : "Finish " + x.start + " on a double") : s.finished ? "finished" : "finished so far";
        bar = [q.tried, x.tries, (p.active ? "Finish " + x.try + " of " + x.tries + " · " : "") + q.won + " done"];
      } else if (x.kind === "nine") {
        big = q.score; sub = s.finished || q.thrown >= 9 ? "points with 9 darts" : p.active && !s.complete ? "Dart " + (q.thrown + 1) + " of 9" : 9 - q.thrown + " darts left";
        bar = [q.thrown, 9, q.thrown ? "Average " + (3 * q.score / q.thrown).toFixed(1) + " per turn" : "No darts yet"];
      } else {
        big = q.target ? q.target.replace(" 50", "") : "✓";
        sub = q.target ? (x.kind === "doubles" ? "Hit this double" : q.target === "Bull" ? "Hit the bull" : "Hit this number") : "All done";
        bar = [q.at, x.targets.length, q.at + " of " + x.targets.length + " · " + q.thrown + ' darts · <span class="num"' + (p.active ? ' id="tclock"' : "") + ">" + D.boards.time(p.active ? D.clock() : p.time) + "</span>"];
      }
      L += '<div class="card' + (p.active || won ? " active" : "") + '" style="--c:' + COLORS[i] + '">' + (tag ? '<span class="tag">' + tag + "</span>" : "") +
        '<div class="name"><i></i>' + esc(p.name) + '</div><div><div class="score num">' + big + '</div><div class="tsub">' + sub + "</div></div>" +
        '<div class="fin">' + ((x.kind === "finish" || x.kind === "practice") && p.active && x.ways.length ? D.coChips(x.ways[0]) : "") + "</div>" +
        '<div class="tprog"><div class="tbar"><i style="width:' + (100 * bar[0] / bar[1]) + '%"></i></div>' + bar[2] + "</div></div>";
    });
    return L + "</div>";
  }

  // ---- classic games
  function rowName(t) { return t === "D" ? "Any double" : t === "T" ? "Any treble" : t; }
  function table(s) {                      // Shanghai and Halve-It: a row per round
    var x = s.special, cols = "minmax(0, 1.2fr) repeat(" + s.players.length + ", minmax(0, 1fr))", rows = x.rows, from = 0, max = 9;
    if (rows.length > max) { from = Math.max(0, Math.min(rows.length - max, (x.row == null ? rows.filter(function (r) { return r.cells.some(function (c) { return c != null; }); }).length : x.row) - 4)); rows = rows.slice(from, from + max); }
    return '<div class="cricket rounds" style="grid-template-rows:1.7fr repeat(' + rows.length + ',1fr)"><div class="row head" style="grid-template-columns:' + cols + '"><div></div>' +
      s.players.map(function (p, i) { return '<div class="pn' + (p.active ? " active" : "") + '" style="--c:' + COLORS[i] + '">' + esc(p.name) + '<span class="pp num">' + x.players[i].score + "</span></div>"; }).join("") + "</div>" +
      rows.map(function (r, k) {
        var now = k + from === x.row;
        return '<div class="row' + (now ? " now" : "") + '" style="grid-template-columns:' + cols + '"><div class="t' + (now ? " open" : "") + '">' + rowName(r.target) + "</div>" + r.cells.map(function (c, i) {
          if (now && i === s.cur && s.turn.length) c = x.players[i].score - s.players[i].committed;
          return '<div class="rc num' + (c < 0 ? " neg" : "") + '">' + (c == null ? "" : c > 0 ? "+" + c : c) + "</div>"; }).join("") + "</div>";
      }).join("") + "</div>";
  }
  function killer(s) {
    var x = s.special;
    return '<div class="cards n' + s.players.length + '">' + s.players.map(function (p, i) {
      var q = x.players[i], dead = q.lives <= 0, L = "";
      for (var k = 0; k < x.max; k++) L += '<svg viewBox="0 0 24 24" class="' + (k < q.lives ? "" : "gone") + '"><path d="M12 21S3 14.5 3 8.5A5 5 0 0 1 12 5.6 5 5 0 0 1 21 8.5C21 14.5 12 21 12 21z"/></svg>';
      return '<div class="card kcard' + (p.active ? " active" : "") + (dead ? " dead" : "") + '" style="--c:' + COLORS[i] + '">' + (dead ? '<span class="tag bust">Out</span>' : p.active ? '<span class="tag">Throwing</span>' : "") +
        '<div class="name"><i></i>' + esc(p.name) + '</div><div><div class="score num">' + (x.only_doubles ? "D" : "") + q.number + '</div><div class="tsub">' +
        (dead ? "Out of the game" : q.killer ? "Killer" : "Hits this to become a killer") + '</div></div><div class="hearts">' + L + "</div></div>";
    }).join("") + "</div>";
  }
  function aimPath(t, cls, color) {        // light up a target: "20", "D16", "T20", "D", "T", "Bull", "Bull 50", "25"
    var st = color ? ' style="fill:' + color + ";stroke:" + color + '"' : "";
    if (t === "Bull" || t === "25" || t === "Bull 50") return '<circle class="' + cls + '"' + st + ' r="' + (t === "Bull 50" ? 7 : 16) + '"/>';
    if (t === "D" || t === "T") return NUM.map(function (n) { return '<path class="' + cls + '"' + st + ' d="' + (t === "D" ? wedge(n, 160, 172) : wedge(n, 97, 109)) + '"/>'; }).join("") + (t === "D" ? aimPath("Bull 50", cls, color) : "");
    var c = t.charAt(0), n = c === "D" || c === "T" ? +t.slice(1) : +t;
    return '<path class="' + cls + '"' + st + ' d="' + (c === "D" ? wedge(n, 160, 172) : c === "T" ? wedge(n, 97, 109) : wedge(n, 16, 170)) + '"/>';
  }
  function classicAim(s) {
    var x = s.special;
    if (s.finished || s.complete) return "";
    if (x.kind === "shanghai" || x.kind === "halve") return aimPath(x.target, "aim");
    if (x.kind === "practice") return x.ways.length ? aimPath(x.ways[0][0] === "Bull" ? "Bull 50" : x.ways[0][0], "aim") : "";
    var me = x.players[s.cur], pre = x.only_doubles ? "D" : "";
    if (!me.killer) return aimPath(pre + me.number, "aim", HEX[s.cur]);
    return x.players.map(function (q, i) { return i === s.cur || q.lives <= 0 ? "" : aimPath(pre + q.number, "aim", HEX[i]); }).join("");
  }
  var TABLE = {shanghai: 1, halve: 1};

  // A party game keeps its picture (animations go on), so it is made once per game and then only updated.
  // Returns the game's module when the page shows one, after putting its picture in `box`.
  function mountParty(s, box) {
    var k = s.special && window.PARTY && window.PARTY[s.special.kind];
    if (!k) { if (party) { if (party.unmount) party.unmount(); party = null; partyId = null; box.innerHTML = ""; } return null; }
    if (!PARTY[s.special.kind]) PARTY[s.special.kind] = k(D);
    if (party && partyId === s.game_id && box.querySelector(".party")) return party;
    if (party && party.unmount) party.unmount();
    party = PARTY[s.special.kind]; partyId = s.game_id;
    box.innerHTML = '<div class="party ' + s.special.kind + '"></div>';
    party.mount(box.firstChild, s);
    return party;
  }
  D.where = where; D.kindOf = kindOf; D.fmt = fmt; D.wedge = wedge;
  function mod(s) { return s.special && window.PARTY && PARTY[s.special.kind]; }

  return {
    fmt: fmt, party: mountParty,
    own: function (s) { var p = mod(s); return !!(p && p.ownBoard); },
    idle: function (s) { var p = mod(s); return p && p.idle ? p.idle(s) : ""; },
    overlay: function (s) { var p = mod(s), k = s.special && s.special.kind; if (p) return p.overlay ? p.overlay(s) : "";
      return TABLE[k] || k === "killer" || k === "practice" ? classicAim(s) : overlay(s); },
    left: function (s) { return TABLE[s.special.kind] ? table(s) : s.special.kind === "killer" ? killer(s) : s.special.kind === "overload" ? stage(s) : training(s); },
    side: function (s) { var p = mod(s); if (p) return p.side ? p.side(s) : ""; return s.special.kind === "overload" ? side(s) : ""; },
    slot: function (s, i) {                // the line under each dart
      var x = s.special, d = x.darts && x.darts[i], p = mod(s);
      if (p) return p.slot ? p.slot(s, i) : s.turn[i].pts + " pts";
      if (x.kind === "overload") return d ? (d.pts ? "+" + fmt(d.pts) : "combo x" + (1 + d.combo / 4)) : "";
      if (x.kind === "finish" || x.kind === "practice" || x.kind === "nine") return s.turn[i].pts + " pts";
      if (TABLE[x.kind]) return x.results[i] ? '<b class="yes">+' + x.results[i] + "</b>" : "–";
      if (x.kind === "killer") { var r = x.results[i]; return !r ? "–" : r.what === "killer" ? '<b class="yes">Killer!</b>' : "−" + r.lives + " " + esc(s.players[r.who].name); }
      return x.results[i] ? '<b class="yes">' + (x.results[i] > 1 ? "Hit, +" + x.results[i] : "Hit") + "</b>" : "–";
    },
    sum: function (s) {
      var x = s.special, p = mod(s);
      if (p) return p.sum ? p.sum(s) : "";
      if (x.kind === "overload") return '<div class="sum"><span>This turn</span><b class="num">' + fmt(x.turn_points) + "</b></div>" +
        (!s.finished && !s.turn.length ? '<div class="hintline big">Your first dart also picks a power-up. A bull takes all three.</div>' : "");
      return "";
    },
    rule: function (s) {
      var p = mod(s); if (p) return p.rule || "";
      return {overload: "Build your combo · highest score wins", clock: "1 to 20 and a bull, in order · doubles and trebles skip ahead", doubles: "Hit every double, in order",
        nine: "As many points as you can with 9 darts", finish: "10 random finishes, one turn each", practice: "Finish on a double, then it starts again", shanghai: "Single + double + treble in one turn wins",
        halve: "Hit the target or your score is halved", killer: "Hit your number, then the others'"}[s.special ? s.special.kind : s.mode] || "";
    },
    after: function (s) {
      if (tKey && tKey.split("/")[0] !== s.game_id) shown = [];
      var fresh = freshDarts(s), p = mod(s);
      if (s.special && s.special.kind === "overload") { effects(s, fresh); roll(s); }
      else { FX.heat(0); lavaHeat(0); document.body.setAttribute("data-heat", 0); shown = []; if (p) p.update(s, document.hidden ? [] : fresh); }
      first = false;
    }
  };
};
