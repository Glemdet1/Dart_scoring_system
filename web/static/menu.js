// The start menu: who plays, what kind of game, which game, its settings, start.
window.Menu = function (D) {
  "use strict";
  var esc = D.esc, HEX = D.HEX, box = document.getElementById("menu");
  var CATS = [["train", "Training", "Get better on your own", "#4ade80"], ["classic", "Classic", "The games you know", "#38bdf8"], ["omega", "Party games", "Big effects, 1 to 4 players", "#fb923c"], ["top", "Leaderboards", "The 10 best results", "#fbbf24"]];
  var ICON = {
    train: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>',
    classic: '<path d="M8 21h8M12 17v4M7 4h10v5a5 5 0 0 1-10 0V4zM7 6H4v1a3 3 0 0 0 3 3M17 6h3v1a3 3 0 0 1-3 3"/>',
    omega: '<path d="M13 3L5 14h6l-1 7 8-11h-6l1-7z"/>',
    top: '<path d="M9 20V9h6v11M3 20v-7h6M15 13h6v7M2 20h20"/><path d="M12 3v3"/>'
  };
  var GAMES = {
    practice: ["train", "Practise a finish", "Pick the finish and the number of darts"],
    clock: ["train", "Around the clock", "1 to 20 in order, doubles skip ahead"],
    doubles: ["train", "Doubles", "Every double, then the bull"],
    finish: ["train", "Finish trainer", "10 random finishes"],
    nine: ["train", "9-dart high score", "As many points as you can with 9 darts"],
    x01: ["classic", "501", "Also 301 and 701"],
    cricket: ["classic", "Cricket", "15 to 20 and bull"],
    shanghai: ["classic", "Shanghai", "Single, double and treble of one number"],
    halve: ["classic", "Halve-It", "Hit the target or lose half your score"],
    killer: ["classic", "Killer", "Take the other players' lives"],
    overload: ["omega", "Overload", "Combos, power-ups, huge scores"],
    wizard: ["omega", "Wizard Duel", "Cast spells until one is left standing"],
    boss: ["omega", "Boss Fight", "All of you against one monster"],
    lava: ["omega", "The Floor is Lava", "Climb with your darts or burn"],
    ships: ["omega", "Battleships", "2 players: find and sink the other fleet"],
    chain: ["omega", "Chain Reaction", "One dart can blow up half the board"],
    target: ["omega", "Random Target", "The board picks what you have to hit"],
    chaos: ["omega", "Chaos Cards", "A new rule every round"],
    cheers: ["omega", "Cheers", "Drinking game: beat the score or drink"]
  };
  var HOW = {
    practice: "Finish on a double. When your darts are used up, the score starts again.",
    clock: "Hit 1 to 20 in order, then a bull. A double skips one number and a treble skips two: hit double 1 and you go on to 3, treble 1 and you go on to 4.",
    doubles: "Hit every double from 1 to 20, then the inner bull.",
    finish: "10 random finishes that get harder. You have 3 darts for each.",
    cricket: "Hit 15 to 20 and the bull three times each to close them. Hit a closed number to score, until everyone has closed it.",
    shanghai: "In round 1 only the 1 counts, in round 2 only the 2, and so on. Hit the single, double and treble in one turn and you win at once.",
    halve: "You start with 40 points, and every round has a target. Hits add points. Miss it with all three darts and your score is cut in half.",
    killer: "Everyone gets a number. Hit your own to become a killer, then hit the others' numbers to take their lives: a double takes two, a treble three.",
    overload: "8 rounds of 3 darts. Every hit builds your combo, a miss halves it. Aim for the glowing hot number. Your first dart each turn also picks a power-up.",
    wizard: "Each part of the board casts a different spell. The last wizard standing wins.",
    boss: "You all play together. Orange numbers are weak spots and do double damage. One hit on a blue number blocks the next attack. When a health bar is gone it gets furious, and then only a treble blocks. On its last bar all other attacks cost two hearts. A bull gives a heart back.",
    lava: "Every point lifts you 1 metre. After each round the lava rises, more every time. Doubles knock the others down. The last one standing wins.",
    ships: "Hide your ships under the numbers. A hit opens that number: water or a ship. A double also opens the next number clockwise, a treble both neighbours. A bull hits a random number, an inner bull two. Sink them all to win.",
    chain: "Hits charge a number. At 3 it explodes and charges both neighbours, and they can explode too. Every explosion in a chain gives more points than the one before. An outer bull charges 5 numbers, an inner bull all of them.",
    target: "Every round the lights stop on something new: a number, any double, any treble, a bull, or green, black and red in one turn. Everyone gets the same target. The highest score wins.",
    nine: "9 darts, and every point counts. See how high you can get.",
    chaos: "You score what you throw, but each round a new card changes the rules. The last round counts double.",
    cheers: "Score higher or lower than the player before you, whatever the screen says, and a sip goes into the glass. If not, you drink it all. A double gives away 1 sip and a treble 2, to whoever has had the fewest. A bull makes everyone else drink. Miss the board and you take a sip. Fewest sips wins, with any drink."
  };
  var MOST = {3: 170, 6: 350}, NO = [1, 2, 4, 5, 7, 8, 11];     // the highest finish with 3 and 6 darts, and what cannot be done below it (169, 168 ...)
  var BASE = {players: ["", ""], cat: "classic", game: "x01", start: "501", out: 1, first: "order", fin: "40", darts: "3", rounds: "7", hits: "whole", lives: "3", level: "normal", ships: "3", len: "8"};
  var m = JSON.parse(JSON.stringify(BASE)), last = null, canClose = false;
  try {
    var sv = JSON.parse(localStorage.getItem("dartMenu") || "null");         // (the last game that was started here)
    if (sv && sv.players && GAMES[sv.game]) { Object.keys(BASE).forEach(function (k) { if (sv[k] == null) sv[k] = BASE[k]; }); m = sv; last = JSON.parse(JSON.stringify(sv)); }
  } catch (e) {}

  function seg(key, items) {
    return '<div class="seg">' + items.map(function (i) {
      var on = String(m[key]) === String(i[0]);
      return '<button type="button" data-set="' + key + '" data-v="' + i[0] + '" class="' + (on ? "on" : "") + '" aria-pressed="' + on + '">' + i[1] + "</button>"; }).join("") + "</div>";
  }
  function title(g, c) { return g === "x01" ? c.start : GAMES[g][1]; }
  function long(c) { return c.game === "practice" ? c.fin + " in " + c.darts + " darts" : title(c.game, c); }
  function problem() {                     // why this game cannot start yet
    if (m.game === "killer" && m.players.length < 2) return "Killer needs at least 2 players.";
    if (m.game === "cheers" && m.players.length < 2) return "Cheers needs at least 2 players.";
    if (m.game === "ships" && m.players.length !== 2) return "Battleships is for 2 players.";
    if (m.game === "practice") {
      var f = +m.fin, max = MOST[m.darts] || 501;
      if (!/^\d+$/.test(m.fin) || f < 2 || f > max) return "Choose a finish from 2 to " + max + ".";
      if (MOST[m.darts] && NO.indexOf(max - f) >= 0) return f + " cannot be finished with " + m.darts + " darts.";
    }
    return "";
  }
  function draw() {
    var h = '<div class="mwrap"><div class="mplayers"><span class="mlab">Playing</span>';
    m.players.forEach(function (n, i) {
      h += '<label class="mchip" style="--c:' + HEX[i] + '"><b></b><input maxlength="14" data-n="' + i + '" placeholder="Player ' + (i + 1) + '" value="' + esc(n) + '" aria-label="Name of player ' + (i + 1) + '">' +
        (m.players.length > 1 ? '<button type="button" data-del="' + i + '" aria-label="Remove player ' + (i + 1) + '">×</button>' : "") + "</label>"; });
    if (m.players.length < 4) h += '<button type="button" class="madd" data-add="1">+ Add player</button>';
    h += '</div><div class="mcats">' + CATS.map(function (c) {
      return '<button type="button" class="mcat" data-cat="' + c[0] + '" aria-pressed="' + (m.cat === c[0]) + '" style="--c:' + c[3] + '"><svg viewBox="0 0 24 24" aria-hidden="true">' + ICON[c[0]] +
        "</svg><b>" + c[1] + "</b><span>" + c[2] + "</span></button>"; }).join("") + "</div>";
    if (m.cat === "top") { box.innerHTML = h + D.boards.page() + (canClose ? '<div class="mgo"><button type="button" data-close="1">Back to the game</button></div>' : "") + "</div>"; return; }
    h += '<div class="mgames">';
    var col = CATS.filter(function (c) { return c[0] === m.cat; })[0][3];
    Object.keys(GAMES).forEach(function (g) { if (GAMES[g][0] === m.cat)
      h += '<button type="button" class="mgame" data-game="' + g + '" aria-pressed="' + (m.game === g) + '" style="--c:' + col + '"><b>' + title(g, m) + "</b><span>" + GAMES[g][2] + "</span></button>"; });
    h += '</div><div class="mopts">';
    if (m.game === "x01") h += "<div><span class=mlab>Start from</span>" + seg("start", [["301", "301"], ["501", "501"], ["701", "701"]]) + "</div><div><span class=mlab>Finish</span>" + seg("out", [[1, "Double out"], [0, "Straight out"]]) + "</div>";
    if (m.game === "practice") h += '<div><span class="mlab">Finish</span><div class="seg mfin"><button type="button" data-step="-1" aria-label="One lower">−</button>' +
      '<input id="mfin" inputmode="numeric" maxlength="3" value="' + esc(m.fin) + '" aria-label="Finish"><button type="button" data-step="1" aria-label="One higher">+</button>' +
      ["32", "40", "60", "81", "100", "121", "170"].map(function (f) { return '<button type="button" data-set="fin" data-v="' + f + '" class="' + (m.fin === f ? "on" : "") + '">' + f + "</button>"; }).join("") +
      "</div></div><div><span class=mlab>Darts to do it in</span>" + seg("darts", [["3", "3"], ["6", "6"], ["9", "9"], ["12", "12"]]) + "</div>";
    if (m.game === "shanghai") h += "<div><span class=mlab>Numbers</span>" + seg("rounds", [["7", "1 to 7"], ["20", "1 to 20"]]) + "</div>";
    if (m.game === "killer") h += "<div><span class=mlab>What counts</span>" + seg("hits", [["whole", "The whole number"], ["double", "Only doubles"]]) + "</div><div><span class=mlab>Lives</span>" + seg("lives", [["3", "3"], ["5", "5"]]) + "</div>";
    if (m.game === "boss") h += "<div><span class=mlab>Difficulty</span>" + seg("level", [["easy", "Easy"], ["normal", "Normal"], ["hard", "Hard"]]) + "</div>";
    if (m.game === "chain" || m.game === "target" || m.game === "chaos" || m.game === "cheers") h += "<div><span class=mlab>Rounds</span>" + seg("len", [["5", "5"], ["8", "8"], ["10", "10"], ["15", "15"]]) + "</div>";
    if (m.game === "ships") h += "<div><span class=mlab>Ships each</span>" + seg("ships", [["2", "2"], ["3", "3"], ["4", "4"], ["5", "5"]]) + "</div>";
    if (m.players.length > 1) h += "<div><span class=mlab>Who starts</span>" + seg("first", [["order", "First player"], ["bull", "Throw for the bull"], ["coin", "Flip a coin"]]) + "</div>";
    if (HOW[m.game]) h += '<p class="mhow">' + HOW[m.game] + "</p>";
    var bad = problem();
    h += '</div><div class="mgo"><button type="button" class="primary" data-go="1"' + (bad ? " disabled" : "") + ">Start " + esc(long(m)) + "</button>" + (bad ? '<span class="mbad">' + bad + "</span>" : "") +
      (last && JSON.stringify(last) !== JSON.stringify(m) ? '<button type="button" data-again="1">Play again: ' + esc(long(last)) + ", " + last.players.length + (last.players.length > 1 ? " players" : " player") + "</button>" : "") +
      (canClose ? '<button type="button" data-close="1">Back to the game</button>' : "") + "</div></div>";
    box.innerHTML = h;
  }
  function boards() {                      // the leaderboards, first those of the game that is chosen now
    var k = {x01: m.start + (+m.out === 1 ? "-double" : "-straight"), shanghai: "shanghai-" + m.rounds, chain: "chain-" + m.len, target: "target-" + m.len, chaos: "chaos-" + m.len}[m.game] || m.game;
    D.boards.open(m.game, k, function () { if (m.cat === "top" && api.isOpen()) draw(); });
  }
  function go(c) {
    if (m.cat === "top" || c === m && problem()) return;
    var names = c.players.map(function (n, i) { return (n || "").trim() || "Player " + (i + 1); });
    last = JSON.parse(JSON.stringify(c)); m = JSON.parse(JSON.stringify(c));
    try { localStorage.setItem("dartMenu", JSON.stringify(last)); } catch (e) {}
    D.act({type: "new", mode: c.game === "x01" ? c.start : c.game, double_out: +c.out === 1, names: names, start: names.length > 1 ? c.first : "order",
      options: {finish: +c.fin, darts: +c.darts, rounds: c.rounds, hits: c.hits, lives: c.lives, level: c.level, ships: c.ships, len: c.len}});
    api.close();
  }
  box.addEventListener("input", function (e) { var n = e.target.getAttribute("data-n"); if (n != null) m.players[+n] = e.target.value;
    if (e.target.id === "mfin") { m.fin = e.target.value.replace(/\D/g, ""); draw(); var f = document.getElementById("mfin"); f.focus(); f.setSelectionRange(f.value.length, f.value.length); } });
  box.addEventListener("click", function (e) {
    var b = e.target.closest("button"); if (!b) return; e.preventDefault();
    var a = function (k) { return b.getAttribute("data-" + k); }, sel = null;
    if (a("add")) { m.players.push(""); sel = 'input[data-n="' + (m.players.length - 1) + '"]'; }
    else if (a("del") != null) { m.players.splice(+a("del"), 1); }
    else if (D.boards.click(b, draw)) return;
    else if (a("cat")) { m.cat = a("cat"); if (m.cat === "top") boards(); else if (GAMES[m.game][0] !== m.cat) m.game = Object.keys(GAMES).filter(function (g) { return GAMES[g][0] === m.cat; })[0]; sel = '[data-cat="' + m.cat + '"]'; }
    else if (a("game")) { m.game = a("game"); sel = '[data-game="' + m.game + '"]'; }
    else if (a("step")) { m.fin = String(Math.max(2, Math.min(501, (+m.fin || 40) + +a("step")))); sel = '[data-step="' + a("step") + '"]'; }
    else if (a("set")) { m[a("set")] = a("v"); sel = '[data-set="' + a("set") + '"][data-v="' + a("v") + '"]'; }
    else if (a("go")) return go(m);
    else if (a("again")) return go(last);
    else if (a("close")) return api.close();
    draw(); if (sel) { var f = box.querySelector(sel); if (f) f.focus(); }
  });
  box.addEventListener("keydown", function (e) { if (e.key === "Enter" && e.target.tagName === "INPUT") go(m); });
  var api = {
    open: function (back) { canClose = !!back; if (m.cat === "top") m.cat = GAMES[m.game][0]; draw(); document.body.classList.add("menu"); box.scrollTop = 0; FX.stop(); },
    close: function () { if (!api.isOpen()) return; document.body.classList.remove("menu"); window.scrollTo(0, 0); D.closed(); },
    isOpen: function () { return document.body.classList.contains("menu"); }
  };
  return api;
};
