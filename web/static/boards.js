// The leaderboards (dartcounter/leaderboard.py): the table that is shown when a game ends, and the page in the menu.
window.Boards = function (D) {
  "use strict";
  var esc = D.esc, all = null, game = "x01", key = null, sure = null;
  function time(s) { s = Math.max(0, Math.round(s)); var h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, x = s % 60; return (h ? h + ":" + (m < 10 ? "0" : "") : "") + m + ":" + (x < 10 ? "0" : "") + x; }
  function show(v, how) { return how === "time" ? time(v) : how === "of10" ? v + " of 10" : D.fmt(v); }
  function date(t) { var d = new Date(t * 1000); return isNaN(d) ? "" : d.getDate() + " " + ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][d.getMonth()]; }

  // now: the id of the game that just ended (its rows light up); edit: with dates, and buttons to take a result away
  function table(b, now, edit) {
    var n = b.cols.length;
    if (!b.rows.length) return '<p class="lnone">No results yet. ' + (edit ? "Finish a game to get on the list." : "") + "</p>";
    return '<table class="ltab"><thead><tr><th></th><th></th>' + b.cols.map(function (c, i) { return '<th class="v' + (i ? "" : " main") + '">' + esc(c[2]) + "</th>"; }).join("") + (edit ? "<th></th><th></th>" : "") + "</tr></thead><tbody>" +
      b.rows.map(function (r, i) {
        var id = r.game + "/" + r.name;
        return '<tr class="r' + (i + 1) + (now && r.game === now ? " mine" : "") + '"><td class="pl num">' + (i + 1) + '</td><td class="who">' + esc(r.name) + "</td>" +
          b.cols.map(function (c, k) { return '<td class="v num' + (k ? "" : " main") + '">' + show(r[c[0]], c[1]) + "</td>"; }).join("") +
          (edit ? '<td class="day">' + (r.when ? date(r.when) : "") + '</td><td class="rm"><button type="button" data-rm="' + i + '" aria-label="Remove ' + esc(r.name) + '">' + (sure === id ? "Remove?" : "×") + "</button></td>" : "") + "</tr>"; }).join("") + "</tbody></table>";
  }
  function ended(s) {                      // the box in the corner when a game is over
    var b = s.leaderboard;
    return '<div class="lbox"><h3>Top 10 <span>' + esc(b.name) + (b.how ? ", " + esc(b.how.toLowerCase()) : "") + "</span></h3>" + table(b, s.game_id) + "</div>";
  }

  function find() { return all.filter(function (b) { return b.key === key; })[0]; }
  function page() {                        // the page in the menu
    if (!all) return '<p class="lnone">Loading…</p>';
    var games = [], b = find(); all.forEach(function (x) { if (games.indexOf(x.game) < 0) games.push(x.game); });
    var ways = all.filter(function (x) { return x.game === game; });
    function btn(k, v, text, on) { return '<button type="button" data-' + k + '="' + v + '" class="' + (on ? "on" : "") + '" aria-pressed="' + on + '">' + esc(text) + "</button>"; }
    return '<div class="lpage"><div class="seg lgames">' + games.map(function (g) { return btn("lgame", g, g === "x01" ? "301, 501, 701" : all.filter(function (x) { return x.game === g; })[0].name, g === game); }).join("") + "</div>" +
      (ways.length > 1 ? '<div class="seg lways">' + ways.map(function (x) { return btn("lkey", x.key, game === "x01" ? x.name + " " + x.how.toLowerCase() : x.how, x.key === key); }).join("") + "</div>" : "") +
      '<div class="lcard">' + table(b, null, true) + "</div></div>";
  }
  return {
    table: table, ended: ended, page: page, time: time,
    open: function (g, k, done) {          // show the boards of game g (and way to play k), fresh from the program
      var x = new XMLHttpRequest(); x.open("GET", "/api/leaderboards?_=" + Date.now());
      x.onload = function () { try { all = JSON.parse(x.responseText); } catch (e) { return; }
        if (g) { game = all.some(function (b) { return b.game === g; }) ? g : game; key = k; }
        if (!find() || find().game !== game) key = all.filter(function (b) { return b.game === game; }).sort(function (a, b) { return b.rows.length - a.rows.length; })[0].key;
        done(); };
      x.send();
    },
    click: function (b, done) {            // a button of the page: true if it was one
      var g = b.getAttribute("data-lgame"), k = b.getAttribute("data-lkey"), rm = b.getAttribute("data-rm");
      if (rm != null) { var r = find().rows[+rm], id = r.game + "/" + r.name;
        if (sure !== id) { sure = id; done(); return true; }
        sure = null; D.act({type: "forget", board: key, game: r.game || null, name: r.name}); find().rows.splice(+rm, 1); done(); return true; }
      if (!g && !k) return false;
      sure = null; if (k) key = k; else { game = g; key = all.filter(function (x) { return x.game === g; }).sort(function (a, c) { return c.rows.length - a.rows.length; })[0].key; }
      done(); return true;
    }
  };
};
