// Keeps the moving pictures smooth on a slow screen (the browser of a TV). When the screen cannot keep up,
// everything gets a step lighter: fewer pixels, fewer sparks, less blinking.
//   Perf.ready(now, last): is it time for the next picture? Every animation asks this, so the screen's speed is known here
//   Perf.scale: 1 .. .4, for the size of a canvas      Perf.few: 1 .. .25, for the number of sparks
window.Perf = (function () {
  "use strict";
  var SCALE = [1, .72, .54, .4], FEW = [1, .6, .4, .25], DAY = 86400000, KEY = "dartPerf";
  var TV = /Tizen|Web0S|WebOS|SMART-?TV|BRAVIA|\bAFT[A-Z]|CrKey|Google ?TV|Android ?TV|HbbTV|NetCast|VIERA|VIDAA|Hisense|\bTV\b/i.test(navigator.userAgent);
  var slow = 0, n = 0, seen = 0, first = 0, me = {level: 0, mode: "auto", tv: TV, scale: 1, few: 1, fps: 0, changed: null};
  function set(level) {
    me.level = Math.max(0, Math.min(3, level)); me.scale = SCALE[me.level]; me.few = FEW[me.level]; n = slow = first = me.fps = 0;
    document.documentElement.classList.toggle("light", me.level > 0); if (me.changed) me.changed();
  }
  function save() { try { localStorage.setItem(KEY, JSON.stringify({mode: me.mode, level: me.level, at: Date.now()})); } catch (e) {} }
  function count(now) {                    // how many pictures a second does this screen manage?
    if (now === seen) return;              // (two animations in the same picture)
    if (!first || now - seen > 1000 || document.hidden) { first = now; n = 0; seen = now; return; }
    seen = now; n++; if (now - first < 2500) return;
    me.fps = Math.round(1000 * n / (now - first)); n = 0; first = now;
    slow = me.fps < 27 ? slow + 1 : 0;     // twice in a row: not just a hiccup
    if (me.mode === "auto" && slow > 1 && me.level < 3) { set(me.level + 1); save(); }
  }
  // 30 pictures a second are plenty for most of it (fast: all that a good screen can show)
  me.ready = function (now, last, fast) {
    count(now); return now - last >= ((fast && !me.level) || (me.fps && me.fps < 50) ? 10 : 28);
  };
  me.choose = function (mode) {            // "auto", "light" or "full", from the settings
    me.mode = mode; set(mode === "light" ? 2 : mode === "auto" && TV ? 1 : 0); save();
  };
  var v = null; try { v = JSON.parse(localStorage.getItem(KEY) || "null"); } catch (e) {}
  if (v && (v.mode === "light" || v.mode === "full")) { me.mode = v.mode; set(v.mode === "light" ? 2 : 0); }
  else { set(v && v.level >= 0 ? (Date.now() - v.at < DAY ? v.level : Math.max(0, v.level - 1)) : TV ? 1 : 0); if (v && me.level < v.level) save(); }      // (a day later it tries a step better)
  return me;
})();
