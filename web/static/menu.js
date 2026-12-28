// The start menu, one page after the other: what kind of game, which game, who plays and its settings. And the leaderboards.
window.Menu = function (D) {
  "use strict";
  var esc = D.esc, HEX = D.HEX.concat(["#f472b6", "#facc15", "#2dd4bf", "#f87171"]), box = document.getElementById("menu");
  var CATS = {train: ["Training", "Get better on your own", "#4ade80", "clock"], classic: ["Classic", "The games you know", "#38bdf8", "x01"], omega: ["Party games", "Big effects, 1 to 4 players", "#fb923c", "wizard"]};     // (name, about, colour, picture)
  var CUP = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 20V9h6v11M3 20v-7h6M15 13h6v7M2 20h20M12 3v3"/></svg>';
  var GAMES = {
    practice: ["train", "Practise a finish", "Pick the finish and the darts"],
    clock: ["train", "Around the clock", "1 to 20 in order"],
    doubles: ["train", "Doubles", "Every double, then the bull"],
    finish: ["train", "Finish trainer", "10 random finishes"],
    nine: ["train", "9-dart high score", "As many points as you can"],
    x01: ["classic", "501", "Also 301, 701 and a dart bot"],
    tournament: ["classic", "Tournament", "3 to 8 players, group or knockout"],
    cricket: ["classic", "Cricket", "15 to 20 and bull"],
    shanghai: ["classic", "Shanghai", "One number per round"],
    halve: ["classic", "Halve-It", "Hit the target or lose half"],
    killer: ["classic", "Killer", "Take the others' lives"],
    overload: ["omega", "Overload", "Combos and power-ups"],
    wizard: ["omega", "Wizard Duel", "Cast spells with your darts"],
    boss: ["omega", "Boss Fight", "All of you against a monster"],
    lava: ["omega", "The Floor is Lava", "Climb or burn"],
    ships: ["omega", "Battleships", "Sink the other fleet"],
    chain: ["omega", "Chain Reaction", "Blow up the board"],
    target: ["omega", "Random Target", "The board picks the target"],
    chaos: ["omega", "Chaos Cards", "A new rule every round"],
    cheers: ["omega", "Cheers", "Drinking game"]
  };
  var HOW = {
    x01: "",
    practice: "Finish on a double. When your darts are used up, the score starts again.",
    clock: "Hit 1 to 20 in order, then a bull. A double skips one number, a treble two.",
    doubles: "Hit every double from 1 to 20, then the inner bull.",
    finish: "10 finishes that get harder, with 3 darts for each.",
    nine: "9 darts, and every point counts.",
    cricket: "Hit 15 to 20 and the bull three times each to close them. A closed number gives you points until everyone has closed it.",
    shanghai: "Round 1 counts only the 1, round 2 only the 2, and so on. Single, double and treble in one turn wins at once.",
    halve: "Every round has a target. Miss it with all three darts and your score is cut in half.",
    killer: "Hit your own number to become a killer, then hit the others' numbers. A double takes two lives, a treble three.",
    overload: "8 rounds. Every hit builds your combo, a miss halves it. Your first dart each turn also picks a power-up.",
    wizard: "Each part of the board casts a different spell. The last one standing wins.",
    boss: "You play together. Orange numbers do double damage, a blue one blocks the next attack, and a bull gives a heart back.",
    lava: "Every point lifts you 1 metre, and the lava rises after each round. Doubles knock the others down.",
    ships: "Hide your ships under the numbers, then find the others. Doubles and trebles open more than one number.",
    chain: "Hits charge a number. At 3 it explodes and charges its neighbours. Long chains give the most points.",
    target: "Every round the lights pick what to hit, the same for everyone. The highest score wins.",
    chaos: "You score what you throw, but each round a new card changes the rules. The last round counts double.",
    cheers: "Score higher or lower than the player before you, as the screen says, or drink what is in the glass. Fewest sips wins, with any drink."
  };
  var MOST = {3: 170, 6: 350}, NO = [1, 2, 4, 5, 7, 8, 11];     // the highest finish with 3 and 6 darts, and what cannot be done below it (169, 168 ...)
  var BASE = {players: ["", ""], game: "x01", start: "501", out: 1, first: "order", fin: "40", darts: "3", rounds: "7", hits: "whole", lives: "3", level: "normal", ships: "3", len: "8",
    legs: "1", vs: "0", bot: "3", follow: "1", format: "group", tlegs: "2"};
  var m = JSON.parse(JSON.stringify(BASE)), last = null, canClose = false, page = "home", cat = "classic";     // page: home, games, setup or top
  try {
    var sv = JSON.parse(localStorage.getItem("dartMenu") || "null");         // (the last game that was started here)
    if (sv && sv.game === "bot") { sv.game = "x01"; sv.vs = "1"; }           // (it was a game of its own once)
    if (sv && sv.players && GAMES[sv.game]) { Object.keys(BASE).forEach(function (k) { if (sv[k] == null) sv[k] = BASE[k]; }); m = sv; last = JSON.parse(JSON.stringify(sv)); }
  } catch (e) {}

  function bot(c) { return c.game === "x01" && c.vs === "1"; }
  function tour(c) { return c.game === "tournament"; }
  function format(c) { return c.players.length > 3 ? c.format : "group"; }
  function most(c) { return tour(c) ? 8 : bot(c) ? 3 : c.game === "ships" ? 2 : 4; }
  function fewest(c) { return tour(c) ? 3 : c.game === "ships" || c.game === "killer" || c.game === "cheers" ? 2 : 1; }
  function choose(key, v) {                // another game can need more or fewer players: the ones too many wait until there is room again
    var was = [most(m), bot(m), tour(m)], all; m[key] = v;
    if (most(m) !== was[0]) {
      all = m.players.concat(m.others || []);
      if (was[2]) all = all.filter(function (n) { return n.trim(); });
      while (all.length < (tour(m) ? 4 : was[1] || was[2] ? 2 : 1)) all.push("");
      m.players = all.slice(0, bot(m) ? 1 : most(m)); m.others = all.slice(m.players.length);
    }
    while (m.players.length < fewest(m)) m.players.push("");
  }
  function how(c) {
    if (tour(c)) return format(c) === "knockout" ? "Lose a match and you are out." : c.players.length < 6 ? "Everyone plays everyone. The best two play the final." : "Two groups. The best two of each play the semi-finals.";
    return bot(c) ? "The bot throws when your darts are out. If it follows you, it plays worse when you do, but never better than its level." : HOW[c.game];
  }
  function long(c) {
    var legs = +(tour(c) ? c.tlegs : c.legs), people = c.players.length + (c.players.length > 1 ? " players" : " player");
    return (c.game === "practice" ? c.fin + " in " + c.darts + " darts" : c.game === "x01" ? c.start + (legs > 1 ? ", first to " + legs : "") : GAMES[c.game][1]) + ", " + (bot(c) ? "bot level " + c.bot : people);
  }
  function problem() {                     // why this game cannot start yet
    if (m.game !== "practice") return "";
    var f = +m.fin, max = MOST[m.darts] || 501;
    if (!/^\d+$/.test(m.fin) || f < 2 || f > max) return "Choose a finish from 2 to " + max + ".";
    return MOST[m.darts] && NO.indexOf(max - f) >= 0 ? f + " cannot be finished with " + m.darts + " darts." : "";
  }

  // ---- the pages
  function pic(g) { return '<img src="/static/pic_' + g + '.jpg" alt="" width="640" height="360">'; }
  function top(back, title) { return '<div class="mtop"><button type="button" data-back="1">‹ ' + back + "</button><h1>" + title + "</h1></div>"; }
  function home() {
    return '<div class="mcats">' + Object.keys(CATS).map(function (c) { var x = CATS[c];
      return '<button type="button" class="mcard big" data-cat="' + c + '" style="--c:' + x[2] + '">' + pic(x[3]) + "<b>" + x[0] + "</b><span>" + x[1] + "</span></button>"; }).join("") + "</div>" +
      '<div class="mfoot"><button type="button" class="mboard" data-top="1">' + CUP + "Leaderboard</button><i></i>" +
      (last ? '<button type="button" data-again="1">Play again: ' + esc(long(last)) + "</button>" : "") + (canClose ? '<button type="button" data-close="1">Back to the game</button>' : "") + "</div>";
  }
  function games() {
    var list = Object.keys(GAMES).filter(function (g) { return GAMES[g][0] === cat; });
    return top("Menu", CATS[cat][0]) + '<div class="mgames' + (list.length > 6 ? " many" : "") + '" style="--c:' + CATS[cat][2] + '">' + list.map(function (g) {
      return '<button type="button" class="mcard" data-game="' + g + '">' + pic(g) + "<b>" + GAMES[g][1] + "</b><span>" + GAMES[g][2] + "</span></button>"; }).join("") + "</div>";
  }
  function opt(name, inner, cls) { return '<div class="mopt ' + (cls || "") + '"><span class="mlab">' + name + "</span>" + inner + "</div>"; }
  function seg(key, items) {
    return '<div class="seg">' + items.map(function (i) {
      var on = String(m[key]) === String(i[0]);
      return '<button type="button" data-set="' + key + '" data-v="' + i[0] + '" class="' + (on ? "on" : "") + '" aria-pressed="' + on + '">' + i[1] + "</button>"; }).join("") + "</div>";
  }
  function count(to, small) { var out = []; for (var n = 1; n <= to; n++) out.push([n, n + (small ? "<small>" + small(n) + "</small>" : "")]); return out; }
  function players() {
    var h = m.players.map(function (n, i) {
      return '<label class="mchip" style="--c:' + HEX[i] + '"><b></b><input maxlength="14" data-n="' + i + '" placeholder="Player ' + (i + 1) + '" value="' + esc(n) + '" aria-label="Name of player ' + (i + 1) + '">' +
        (m.players.length > fewest(m) ? '<button type="button" data-del="' + i + '" aria-label="Remove player ' + (i + 1) + '">×</button>' : "") + "</label>"; }).join("");
    if (bot(m)) h += '<span class="mchip mfix" style="--c:' + HEX[m.players.length] + '"><b></b>Bot level ' + m.bot + "</span>";
    return '<div class="mplayers">' + h + (m.players.length < most(m) ? '<button type="button" class="madd" data-add="1">+ Add player</button>' : "") + "</div>";
  }
  function setup() {
    var g = m.game, x01 = g === "x01" || tour(m), two = tour(m) || m.players.length + bot(m) === 2, bad = problem(), text = how(m);
    var best = two ? function (n) { return "of " + (2 * n - 1); } : null, rounds = g === "chain" || g === "target" || g === "chaos" || g === "cheers";
    var h = opt("Players", players(), "wide");
    if (g === "x01") h += opt("Dart bot", seg("vs", [["0", "Off"], ["1", "Play against it"]]));
    if (bot(m)) h += opt("If you play badly", seg("follow", [["1", "It follows you"], ["0", "It keeps its level"]])) + opt("Level (points per turn)", seg("bot", count(10, function (l) { return 15 + 5 * l; })), "wide mnum");
    if (tour(m) && m.players.length > 3) h += opt("How", seg("format", [["group", "Group, then final"], ["knockout", "Knockout"]]));
    if (x01) h += opt("Start from", seg("start", [["301", "301"], ["501", "501"], ["701", "701"]])) + opt("Finish", seg("out", [[1, "Double out"], [0, "Straight out"]])) +
      opt(two ? "Legs: first to (best of)" : "Legs: first to", seg(tour(m) ? "tlegs" : "legs", count(10, best)), "wide mnum");
    if (g === "practice") h += opt("Finish", '<div class="seg mfin"><button type="button" data-step="-1" aria-label="One lower">−</button>' +
      '<input id="mfin" inputmode="numeric" maxlength="3" value="' + esc(m.fin) + '" aria-label="Finish"><button type="button" data-step="1" aria-label="One higher">+</button>' +
      ["32", "40", "60", "81", "100", "121", "170"].map(function (f) { return '<button type="button" data-set="fin" data-v="' + f + '" class="' + (m.fin === f ? "on" : "") + '">' + f + "</button>"; }).join("") + "</div>", "wide") +
      opt("Darts to do it in", seg("darts", [["3", "3"], ["6", "6"], ["9", "9"], ["12", "12"]]));
    if (g === "shanghai") h += opt("Numbers", seg("rounds", [["7", "1 to 7"], ["20", "1 to 20"]]));
    if (g === "killer") h += opt("What counts", seg("hits", [["whole", "The whole number"], ["double", "Only doubles"]])) + opt("Lives", seg("lives", [["3", "3"], ["5", "5"]]));
    if (g === "boss") h += opt("Difficulty", seg("level", [["easy", "Easy"], ["normal", "Normal"], ["hard", "Hard"]]));
    if (rounds) h += opt("Rounds", seg("len", [["5", "5"], ["8", "8"], ["10", "10"], ["15", "15"]]));
    if (g === "ships") h += opt("Ships each", seg("ships", [["2", "2"], ["3", "3"], ["4", "4"], ["5", "5"]]));
    if (m.players.length > 1 || bot(m)) h += opt("Who starts", seg("first", [["order", tour(m) ? "As drawn" : "First player"], ["bull", "Throw for the bull"], ["coin", "Flip a coin"]]));
    return top(CATS[cat][0], GAMES[g][1]) + '<div class="msetup"><div class="mabout">' + pic(g) + (text ? "<p>" + text + "</p>" : "") + '</div><div class="mopts">' + h + "</div>" +
      '<div class="mgo"><button type="button" class="primary" data-go="1"' + (bad ? " disabled" : "") + ">Start</button>" + (bad ? '<span class="mbad">' + bad + "</span>" : "") + "</div></div>";
  }
  function draw() { box.innerHTML = '<div class="mwrap p-' + page + '">' + (page === "home" ? home() : page === "games" ? games() : page === "setup" ? setup() : top("Menu", "Leaderboard") + D.boards.page()) + "</div>"; }
  function show(p, focus) { page = p; draw(); box.scrollTop = 0; window.scrollTo(0, 0); var f = focus && box.querySelector(focus); if (f) f.focus({preventScroll: true}); }
  function back() {
    if (page === "setup") show("games", '[data-game="' + m.game + '"]');
    else if (page !== "home") show("home", page === "top" ? "[data-top]" : '[data-cat="' + cat + '"]');
    else if (canClose) api.close();
  }
  function boards() {                      // the leaderboards, first those of the game that was chosen last
    var k = {shanghai: "shanghai-" + m.rounds, chain: "chain-" + m.len, target: "target-" + m.len, chaos: "chaos-" + m.len}[m.game] || m.game, g = tour(m) ? "x01" : m.game;
    D.boards.open(g, g === "x01" ? m.start + (+m.out === 1 ? "-double" : "-straight") : k, function () { if (page === "top" && api.isOpen()) draw(); });
  }
  function go(c) {
    if (c === m && problem()) return;
    var names = c.players.map(function (n, i) { return (n || "").trim() || "Player " + (i + 1); }), x01 = c.game === "x01" || tour(c);
    last = JSON.parse(JSON.stringify(c)); m = JSON.parse(JSON.stringify(c));
    try { localStorage.setItem("dartMenu", JSON.stringify(last)); } catch (e) {}
    D.act({type: "new", tournament: tour(c), mode: x01 ? c.start : c.game, double_out: +c.out === 1, names: names, start: names.length > 1 || bot(c) ? c.first : "order",
      options: {finish: +c.fin, darts: +c.darts, rounds: c.rounds, hits: c.hits, lives: c.lives, level: c.level, ships: c.ships, len: c.len, legs: x01 ? +(tour(c) ? c.tlegs : c.legs) : 1, bot: bot(c) ? +c.bot : 0, follow: +c.follow, format: format(c), start: c.first}});
    api.close();
  }
  box.addEventListener("input", function (e) { var n = e.target.getAttribute("data-n"); if (n != null) m.players[+n] = e.target.value;
    if (e.target.id === "mfin") { m.fin = e.target.value.replace(/\D/g, ""); draw(); var f = document.getElementById("mfin"); f.focus(); f.setSelectionRange(f.value.length, f.value.length); } });
  box.addEventListener("click", function (e) {
    var b = e.target.closest("button"); if (!b) return; e.preventDefault();
    var a = function (k) { return b.getAttribute("data-" + k); }, sel = null;
    if (a("cat")) { cat = a("cat"); return show("games", ".mcard"); }
    if (a("game")) { choose("game", a("game")); return show("setup", "[data-go]"); }
    if (a("top")) { show("top", "[data-back]"); return boards(); }
    if (a("back")) return back();
    if (a("go")) return go(m);
    if (a("again")) return go(last);
    if (a("close")) return api.close();
    if (page === "top") { D.boards.click(b, draw); return; }
    if (a("add")) { m.players.push(""); sel = 'input[data-n="' + (m.players.length - 1) + '"]'; }
    else if (a("del") != null) m.players.splice(+a("del"), 1);
    else if (a("step")) { m.fin = String(Math.max(2, Math.min(501, (+m.fin || 40) + +a("step")))); sel = '[data-step="' + a("step") + '"]'; }
    else if (a("set")) { choose(a("set"), a("v")); sel = '[data-set="' + a("set") + '"][data-v="' + a("v") + '"]'; }
    draw(); if (sel) { var f = box.querySelector(sel); if (f) f.focus(); }
  });
  box.addEventListener("keydown", function (e) { if (e.key === "Enter" && e.target.tagName === "INPUT") go(m); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && api.isOpen()) back(); });
  var api = {
    open: function (can) { canClose = !!can; cat = GAMES[m.game][0]; document.body.classList.add("menu"); show("home"); FX.stop(); },
    close: function () { if (!api.isOpen()) return; document.body.classList.remove("menu"); window.scrollTo(0, 0); D.closed(); },
    isOpen: function () { return document.body.classList.contains("menu"); }
  };
  return api;
};
