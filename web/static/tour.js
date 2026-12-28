// The screen between two matches of a tournament: the next match (or the winner), the tables of the groups and the knockout rounds.
window.Tour = function (D) {
  "use strict";
  var esc = D.esc;
  function times(n, one) { return n + " " + one + (n === 1 ? "" : "s"); }
  function numbers(t, test) { var out = []; t.matches.forEach(function (m, k) { if (test(m)) out.push(k); }); return out; }
  function who(t, m, side) { var p = m.players[side]; return p === null ? '<span class="topen">' + esc(m.open[side] || "") + "</span>" : esc(t.names[p]); }
  function state(t, k) { return t.matches[k].won ? " done" : k === t.now ? " next" : ""; }
  function lost(m, side) { return m.won && m.won[side] < m.won[1 - side] ? " lost" : ""; }

  // ---------- on top ----------
  function next(s, t, tv) {
    var m = t.matches[t.now];
    function big(side) { return '<b style="color:' + D.HEX[side] + '">' + who(t, m, side) + "</b>"; }      // (the colours they have in the match)
    return '<div class="tbox ttop"><div class="tinfo"><span>Next match</span><b>' + esc(t.stage) + "</b><span>Match " + (t.now + 1) + " of " + t.matches.length + "</span></div>" +
      '<div class="tvs">' + big(0) + "<i>vs</i>" + big(1) + "</div>" +
      '<div class="tgo"><span>' + esc(s.mode) + ", " + (s.legs ? "first to " + times(s.legs.to, "leg") : "one leg") + "</span>" +
      (tv ? "<span>Press start on the PC or a phone</span>" : '<button type="button" class="primary" data-tour="start">Start match</button>') + "</div></div>";
  }
  function over(t, tv) {
    var m = t.matches[t.matches.length - 1], side = m.players[0] === t.winner ? 0 : 1;
    return '<div class="tbox ttop tover"><div class="tinfo"><span>Tournament over</span><span>' + times(t.names.length, "player") + ", " + t.matches.length + " matches</span></div>" +
      '<div class="twin"><span>Winner</span><b>' + esc(t.names[t.winner]) + "</b><span>Beat " + who(t, m, 1 - side) + " " + m.won[side] + "–" + m.won[1 - side] + " in the final</span></div>" +
      '<div class="tgo">' + (tv ? "" : '<div><button type="button" class="primary" data-tour="again">Play again</button><button type="button" data-tour="menu">Menu</button></div>') + "</div></div>";
  }

  // ---------- groups ----------
  function table(t, rows) {
    var any = rows.some(function (r) { return r.played; });
    return '<table class="ltab"><thead><tr><th></th><th></th><th>Played</th><th>Won</th><th>Legs</th><th>Average</th></tr></thead><tbody>' +
      rows.map(function (r, i) {
        return "<tr" + (any && i < 2 ? ' class="on"' : "") + '><td class="pl num">' + (i + 1) + '</td><td class="who">' + esc(t.names[r.player]) + '</td><td class="v num">' + r.played + '</td><td class="v num main">' + r.won +
          '</td><td class="v num">' + r.legs[0] + "–" + r.legs[1] + '</td><td class="v num">' + (r.avg === null ? "–" : r.avg.toFixed(1)) + "</td></tr>"; }).join("") + "</tbody></table>";
  }
  function list(t, ks) {                   // the matches of a group, numbered in the order of play
    return '<div class="tlist">' + ks.map(function (k) {
      var m = t.matches[k];
      return '<div class="tl' + state(t, k) + '"><i class="num">' + (k + 1) + '</i><span class="a' + lost(m, 0) + '">' + who(t, m, 0) + '</span><b class="num">' + (m.won ? m.won[0] + "–" + m.won[1] : "vs") + '</b><span class="' + lost(m, 1) + '">' + who(t, m, 1) + "</span></div>"; }).join("") + "</div>";
  }
  function head(text, note) { return "<h3>" + esc(text) + (note ? "<span>" + note + "</span>" : "") + "</h3>"; }

  // ---------- knockout ----------
  function feeder(t, m, side, before) {    // the match of the round before that this place comes from, null if the player skipped that round
    var p = m.players[side], nr = /(\d+)$/.exec(m.open[side] || "");
    if (p === null) return before[nr ? nr[1] - 1 : 0];
    return before.filter(function (k) { return t.matches[k].won && t.matches[k].players.indexOf(p) >= 0; }).concat(null)[0];
  }
  function bracket(t) {
    var rounds = ["Quarter-final", "Semi-final", "Final"].map(function (st) { return numbers(t, function (m) { return m.stage === st; }); }).filter(function (r) { return r.length; });
    var c = rounds.length - 1, cols = [rounds[c]];       // from the final back: every match has two places in the column before it
    for (; c > 0; c--) cols.unshift(cols[0].reduce(function (a, k) { return a.concat(k === null ? [null, null] : [0, 1].map(function (side) { return feeder(t, t.matches[k], side, rounds[c - 1]); })); }, []));
    return '<div class="tko">' + cols.map(function (col, c) {
      return '<div class="tround">' + head(t.matches[rounds[c][0]].stage + (rounds[c].length > 1 ? "s" : "")) + '<div class="tslots">' + col.map(function (k, i) {
        var last = c === cols.length - 1, alone = !last && col[i % 2 ? i - 1 : i + 1] === null;      // (alone: the other half of the pair skipped this round, so it gets the room of both)
        if (k === null) return alone && i % 2 === 0 ? '<div class="tslot two"></div>' : "";
        var m = t.matches[k], fed = c && (cols[c - 1][2 * i] !== null || cols[c - 1][2 * i + 1] !== null);
        return '<div class="tslot' + (fed ? " in" : "") + (last ? "" : alone ? " two out" : i % 2 ? " out down" : " out up") + '"><div class="tm' + state(t, k) + '">' + [0, 1].map(function (side) {
          return '<div class="' + lost(m, side) + '"><span>' + who(t, m, side) + '</span><b class="num">' + (m.won ? m.won[side] : "") + "</b></div>"; }).join("") + "</div></div>"; }).join("") + "</div></div>"; }).join("") + "</div>";
  }

  function html(s, tv) {
    var t = s.tour, g = t.groups, ko = '<div class="tbox tkobox">' + bracket(t) + "</div>", body;
    if (!g.length) body = ko;
    else if (t.names.length === 5) body = '<div class="tside"><div class="tbox">' + head("Group", "Top 2 play the final") + table(t, g[0]) + "</div>" + ko + '</div><div class="tbox">' + head("Matches") + list(t, numbers(t, function (m) { return m.stage === "Group"; })) + "</div>";      // (ten matches: too many below the table)
    else body = g.map(function (rows, i) {
      var title = g.length > 1 ? "Group " + "AB".charAt(i) : "Group";
      return '<div class="tbox">' + head(title, g.length > 1 ? "Top 2 go on" : "Top 2 play the final") + table(t, rows) + list(t, numbers(t, function (m) { return m.stage === title; })) + "</div>"; }).join("") + ko;
    return '<div class="twrap">' + (t.now === null ? over(t, tv) : next(s, t, tv)) + '<div class="tbody g' + g.length + " p" + t.names.length + '">' + body + "</div></div>";
  }
  return {html: html};
};
