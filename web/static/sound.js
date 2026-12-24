// Sound comes from the web page, so every screen (TV, PC, phone) plays its own. Each screen has its own on/off.
// Files are web/sounds/<name>.<mp3|wav|ogg|m4a>; a name without a file is simply silent.
// The caller only says the total of a turn: call_0 ... call_180, call_noscore, call_gameshot.
window.Sound = (function () {
  "use strict";
  var on = false, ctx = null, files = {}, buf = {}, busy = {}, watchers = [], woke = 0;
  try { on = localStorage.getItem("dartSound") === "1"; } catch (e) {}
  function changed() { watchers.forEach(function (f) { f(); }); }
  function get(url, type, cb, fail) {
    var x = new XMLHttpRequest(); x.open("GET", url); x.responseType = type;
    x.onload = function () { if (x.status === 200) cb(x.response); else fail(); }; x.onerror = fail; x.send();
  }
  (function list() { get("/api/sounds", "text", function (t) {
    try { JSON.parse(t).forEach(function (f) { files[f.replace(/\.[a-z0-9]+$/, "")] = f; }); } catch (e) {}
    changed(); if (ready()) preload();
  }, function () { setTimeout(list, 3000); }); })();
  function ready() { return on && ctx && ctx.state === "running"; }
  function load(name, then) {
    if (buf[name]) { if (then) then(); return; }
    if (!files[name] || !ctx) return;
    if (busy[name]) { if (then) busy[name].push(then); return; }
    busy[name] = then ? [then] : [];
    get("/sounds/" + files[name], "arraybuffer", function (a) {
      ctx.decodeAudioData(a, function (b) { buf[name] = b; var q = busy[name]; delete busy[name]; q.forEach(function (f) { f(); }); },
        function () { delete busy[name]; });
    }, function () { delete busy[name]; });
  }
  function preload() { Object.keys(files).forEach(function (n) { if (n.indexOf("call_") !== 0) load(n); }); }
  // Browsers only allow sound after a press on the page: any press wakes it up again
  function unlock() {
    if (!on) return;
    var A = window.AudioContext || window.webkitAudioContext; if (!A) return;
    if (!ctx) { ctx = new A(); woke = Date.now(); }       // (it may be running at once)
    if (ctx.state !== "running") { woke = Date.now(); var p = ctx.resume(); if (p && p.then) p.then(function () { changed(); preload(); }); }
    else preload();
    changed();
  }
  ["pointerdown", "keydown", "touchend"].forEach(function (e) { document.addEventListener(e, unlock, true); });

  function play(name, vol, rate) {
    if (!ready()) return;
    var asked = Date.now();
    load(name, function () {
      if (Date.now() - asked > 1500) return;       // came too late to make sense
      var s = ctx.createBufferSource(), v = ctx.createGain();
      s.buffer = buf[name]; s.playbackRate.value = rate || 1; v.gain.value = vol == null ? 1 : vol;
      s.connect(v); v.connect(ctx.destination); s.start();
    });
  }

  // ---- the caller: once per turn, when the third dart is in (a corrected total is called again)
  var turnKey = null, said = null, timer = 0, lastWin;
  function say(name) { clearTimeout(timer); timer = setTimeout(function () { play(name); }, 900); }
  function caller(s) {
    var nine = s.mode === "nine";          // (9-dart high score: turn totals are called as in 501)
    if (s.special && !nine || s.mode === "cricket" || s.bull) { turnKey = null; }
    else {
      var turns = s.players.reduce(function (n, p) { return n + p.turns; }, 0), key = s.game_id + "/" + turns;
      if (s.finished) { turnKey = null; }
      else {
        if (turnKey !== null && key !== turnKey && turnKey.split("/")[0] === s.game_id && said === null && turns === +turnKey.split("/")[1] + 1) {
          var n = s.players.length, e = s.players[(s.cur + n - 1) % n].last;      // pulled out before 3 darts were seen
          if (e) say(e.bust ? "call_noscore" : "call_" + e.total);
        }
        if (key !== turnKey) { turnKey = key; said = null; }
        var now = s.bust ? "call_noscore" : s.complete ? "call_" + s.turn_total : null;
        if (now && now !== said) { said = now; say(now); }
        else if (!now && s.turn.length < 3 && said) { clearTimeout(timer); said = null; }
      }
    }
    var win = s.finished ? s.game_id : null;
    if (win && win !== lastWin && lastWin !== undefined) { if (!s.special) say("call_gameshot"); else if (nine) say("call_" + s.turn_total); }
    lastWin = win;
  }
  return {
    play: play, caller: caller, has: function (n) { return !!files[n]; }, any: function () { return Object.keys(files).length > 0; },
    isOn: function () { return on; }, ready: ready, watch: function (f) { watchers.push(f); f(); },
    toggle: function () {
      if (on && !ready()) { unlock(); return; }
      if (on && Date.now() - woke < 800) return;       // this very press just woke the sound up
      on = !on; try { localStorage.setItem("dartSound", on ? "1" : "0"); } catch (e) {}
      if (on) unlock(); changed();
    }
  };
})();
