// Realistic flowing lava on a canvas, drawn by the graphics card (WebGL) at low resolution and scaled up, so that
// a slow TV can show it too. Above the surface the canvas is see-through.
//   var l = Lava(canvas); l.level = .4 (0 = none, 1 = full); l.heat = .5 (how wild); l.start(); l.stop();
// The surface glides to a new level. Without WebGL a simple moving gradient is drawn instead.
window.Lava = function (cv) {
  "use strict";
  var VS = "attribute vec2 p;void main(){gl_Position=vec4(p,0.,1.);}";
  var FS = "precision highp float;uniform vec2 R;uniform float T,L,H,M,F;" +
    "float h(vec2 p){p=fract(p*vec2(123.34,345.45));p+=dot(p,p+34.345);return fract(p.x*p.y);}" +
    "float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}" +
    "float fb(vec2 p){float v=0.,a=.5;for(int i=0;i<5;i++){v+=a*n(p);p=mat2(1.6,1.2,-1.2,1.6)*p+3.1;a*=.5;}return v;}" +
    "void main(){vec2 u=gl_FragCoord.xy/R;float as=R.x/R.y;vec2 q=vec2(u.x*as,u.y);float t=M;" +
    // the surface: slow swell, small ripples
    "float s=L+(.010+.016*H)*sin(q.x*5.+T*1.3)+(.007+.012*H)*sin(q.x*11.-T*1.9)+.02*(n(vec2(q.x*7.,T*.8))-.5);" +
    "float d=s-u.y;" +
    // flames and glow just above the surface
    "float fl=fb(vec2(q.x*7.,u.y*5.-F))*(.10+.16*H)+.012;" +
    "if(d<0.){float k=clamp(1.+d/fl,0.,1.);float g=exp(d*7.)*(.30+.25*H);vec3 c=mix(vec3(1.,.22,.03),vec3(1.,.78,.28),k*k);float a=clamp(k*k*.85+g,0.,1.)*step(.002,L);gl_FragColor=vec4(c*a,a);return;}" +
    // the melt: folded noise, dark crust plates with glowing cracks between them
    "vec2 w=q*vec2(4.2,5.6)+vec2(t*.7,t*.35);vec2 f=vec2(fb(w+t),fb(w+vec2(5.2,1.3)-t*.8));float v=fb(w+2.1*f);" +
    "float crack=1.-abs(2.*fb(w*1.25+1.5*f+vec2(0.,t*.6))-1.);crack=pow(clamp(crack,0.,1.),5.-2.*H);" +
    "float hot=clamp(crack*1.1+smoothstep(.45,.85,v)*(.55+.5*H),0.,1.4);hot+=exp(-d*26.)*1.05;" +
    "vec3 c=mix(vec3(.085,.02,.018),vec3(.52,.06,.015),smoothstep(0.,.35,hot));c=mix(c,vec3(1.,.33,.03),smoothstep(.3,.72,hot));" +
    "c=mix(c,vec3(1.,.80,.30),smoothstep(.7,1.08,hot));c=mix(c,vec3(1.,.97,.8),smoothstep(1.1,1.5,hot));" +
    "gl_FragColor=vec4(c,1.);}";
  var gl = null, prog, U = {}, raf = 0, tt = 0, tm = 0, tf = 0, cur = 0, last = 0, g2 = null;
  var me = {level: 0, heat: .3, calm: false};

  function sh(type, src) { var s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); return s; }
  function init() {
    try { gl = cv.getContext("webgl", {alpha: true, premultipliedAlpha: true, antialias: false, powerPreference: "low-power"}); } catch (e) {}
    if (gl) {
      prog = gl.createProgram();
      gl.attachShader(prog, sh(gl.VERTEX_SHADER, VS)); gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, FS)); gl.linkProgram(prog);
      if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) { if (window.console) console.error("lava:", gl.getProgramInfoLog(prog)); gl = null; }
    }
    if (!gl) { g2 = cv.getContext("2d"); if (!g2) { var c2 = cv.cloneNode(); cv.parentNode.replaceChild(c2, cv); cv = c2; g2 = cv.getContext("2d"); } return; }
    gl.useProgram(prog);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    var p = gl.getAttribLocation(prog, "p"); gl.enableVertexAttribArray(p); gl.vertexAttribPointer(p, 2, gl.FLOAT, false, 0, 0);
    ["R", "T", "L", "H", "M", "F"].forEach(function (k) { U[k] = gl.getUniformLocation(prog, k); });
  }
  function size() {
    var w = cv.clientWidth, h = cv.clientHeight; if (!w || !h) return false;
    var k = Math.min(1, 520 * Perf.scale / Math.max(w, h)), W = Math.max(2, Math.round(w * k)), H = Math.max(2, Math.round(h * k));
    if (cv.width !== W || cv.height !== H) { cv.width = W; cv.height = H; }
    return true;
  }
  function frame(now) {
    raf = requestAnimationFrame(frame);
    if (!Perf.ready(now, last)) return;
    var dt = Math.min(.2, (now - last) / 1000); last = now;
    cur += (me.level - cur) * Math.min(1, dt * 1.6); if (Math.abs(me.level - cur) < .0005) cur = me.level;
    if (!size()) return;
    var c = dt * (me.calm ? .35 : 1), heat = me.calm ? 0 : me.heat, t = tt += c; tm += c * (.10 + .16 * heat); tf += c * (1.1 + heat);      // melt and flames keep their place when the heat changes
    if (gl) {
      gl.viewport(0, 0, cv.width, cv.height); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
      if (cur <= .001 && me.level <= .001) return;
      gl.uniform2f(U.R, cv.width, cv.height); gl.uniform1f(U.T, t); gl.uniform1f(U.M, tm); gl.uniform1f(U.F, tf); gl.uniform1f(U.L, cur); gl.uniform1f(U.H, heat);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    } else if (g2) {
      g2.clearRect(0, 0, cv.width, cv.height);
      var y = cv.height * (1 - cur), gr = g2.createLinearGradient(0, y, 0, cv.height);
      gr.addColorStop(0, "#ffd36b"); gr.addColorStop(.06, "#ff7a1f"); gr.addColorStop(.5, "#a3231f"); gr.addColorStop(1, "#3a0a0a");
      g2.fillStyle = gr; g2.beginPath(); g2.moveTo(0, cv.height);
      for (var x = 0; x <= cv.width; x += 8) g2.lineTo(x, y + Math.sin(x / 22 + t * 1.6) * 3);
      g2.lineTo(cv.width, cv.height); g2.fill();
    }
  }
  me.surface = function () { return cur; };            // where the surface is right now (0..1 from the bottom)
  me.jump = function (l) { me.level = cur = l; };
  me.start = function () { if (!gl && !g2) init(); if (!raf) { if (cur <= .001) tt = tm = tf = 0; last = performance.now() - 40; raf = requestAnimationFrame(frame); } };
  me.stop = function () { cancelAnimationFrame(raf); raf = 0; };
  me.free = function () { me.stop(); var e = gl && gl.getExtension("WEBGL_lose_context"); if (e) e.loseContext(); };      // for good
  cv.addEventListener("webglcontextlost", function (e) { e.preventDefault(); }); cv.addEventListener("webglcontextrestored", init);
  return me;
};
