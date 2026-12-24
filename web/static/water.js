// The sea seen from above, drawn by the graphics card (WebGL) at low resolution and scaled up, so that a slow TV can show it too.
//   var w = Water(canvas); w.start(); w.splash(x, y, 1); w.stop();      (x, y: 0..1 of the canvas, from the top left)
window.Water = function (cv) {
  "use strict";
  var N = 8, VS = "attribute vec2 p;void main(){gl_Position=vec4(p,0.,1.);}";
  var FS = "precision highp float;uniform vec2 R;uniform float T;uniform vec4 D[8];" +
    "float h(vec2 p){p=fract(p*vec2(123.34,345.45));p+=dot(p,p+34.345);return fract(p.x*p.y);}" +
    "float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}" +
    // a soft swell, and rings around every splash
    "float r(vec2 p){float v=0.;for(int i=0;i<8;i++){float d=distance(p,D[i].xy)-D[i].z*.30;v+=D[i].w*sin(d*75.)*exp(-d*d*260.)*exp(-D[i].z*1.7);}return v;}" +
    "float w(vec2 p){float t=T*.35;vec2 q=p*2.6+.55*vec2(n(p*2.+t*.5),n(p*2.+9.-t*.4));return n(q+vec2(t,t*.4))*.62+n(q*2.3-vec2(t*.9,-t*.5))*.27+n(q*5.1+vec2(-t,t*1.3))*.11+r(p)*.34;}" +
    // the net of light that sun makes in water: the lines between moving cells
    "vec2 o(vec2 i){vec2 k=vec2(h(i),h(i+17.7));return .5+.42*sin(T*.75+6.283*k);}" +
    "float net(vec2 p){vec2 i=floor(p),f=p-i;float a=9.,b=9.;for(int y=-1;y<=1;y++)for(int x=-1;x<=1;x++){vec2 g=vec2(float(x),float(y)),k=g+o(i+g)-f;float d=dot(k,k);if(d<a){b=a;a=d;}else if(d<b)b=d;}return exp(-9.*(sqrt(b)-sqrt(a)));}" +
    "void main(){vec2 p=gl_FragCoord.xy/R.y;float e=.007,a=w(p),x=w(p+vec2(e,0.))-a,y=w(p+vec2(0.,e))-a;" +
    "vec3 m=normalize(vec3(-x*2.3,-y*2.3,e*5.));vec3 l=normalize(vec3(-.45,.6,.66));float f=max(0.,dot(m,l)),s=pow(max(0.,reflect(-l,m).z),26.);" +
    "vec2 b=p+m.xy*.05;float c1=net(b*5.2),c2=net(b*8.7+4.);" +
    "vec3 c=mix(vec3(.012,.165,.330),vec3(.035,.420,.560),clamp(a*1.25-.12+.25*(n(p*1.2+T*.03)-.5),0.,1.));" +
    "c*=.62+.55*f;c+=vec3(.20,.55,.60)*(c1*c1*.34+c2*c2*.16);c+=vec3(.85,.97,1.)*s*.20;c+=vec3(.6,.85,.9)*max(0.,r(p))*.55;" +
    "gl_FragColor=vec4(c,1.);}";
  var gl = null, g2 = null, prog, U = {}, raf = 0, last = 0, time = 0, drops = [], next = 0, me = {calm: false};
  for (var i = 0; i < N; i++) drops.push([0, 0, 99, 0]);

  function sh(type, src) { var s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); return s; }
  function init() {
    try { gl = cv.getContext("webgl", {alpha: false, antialias: false, powerPreference: "low-power"}); } catch (e) {}
    if (gl) {
      prog = gl.createProgram(); gl.attachShader(prog, sh(gl.VERTEX_SHADER, VS)); gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, FS)); gl.linkProgram(prog);
      if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) { if (window.console) console.error("water:", gl.getProgramInfoLog(prog)); gl = null; }
    }
    if (!gl) { g2 = cv.getContext("2d"); if (!g2) { var c = cv.cloneNode(); cv.parentNode.replaceChild(c, cv); cv = c; g2 = cv.getContext("2d"); } return; }
    gl.useProgram(prog); gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    var p = gl.getAttribLocation(prog, "p"); gl.enableVertexAttribArray(p); gl.vertexAttribPointer(p, 2, gl.FLOAT, false, 0, 0);
    U.R = gl.getUniformLocation(prog, "R"); U.T = gl.getUniformLocation(prog, "T"); U.D = gl.getUniformLocation(prog, "D[0]");
  }
  function frame(now) {
    raf = requestAnimationFrame(frame);
    if (!Perf.ready(now, last)) return;
    var dt = Math.min(.2, (now - last) / 1000), w = cv.clientWidth, h = cv.clientHeight; last = now;
    time += dt * (me.calm ? .4 : 1);
    if (!w || !h) return;
    var k = Math.min(1, 720 * Perf.scale / Math.max(w, h)), W = Math.max(2, Math.round(w * k)), H = Math.max(2, Math.round(h * k));
    if (cv.width !== W || cv.height !== H) { cv.width = W; cv.height = H; }
    drops.forEach(function (d) { d[2] += dt; });
    if (gl) {
      gl.viewport(0, 0, W, H); gl.uniform2f(U.R, W, H); gl.uniform1f(U.T, time + 40);
      var a = []; drops.forEach(function (d) { a.push(d[0] * W / H, 1 - d[1], d[2], d[2] < 5 ? d[3] : 0); });
      gl.uniform4fv(U.D, new Float32Array(a)); gl.drawArrays(gl.TRIANGLES, 0, 3);
    } else if (g2) {
      var q = g2.createLinearGradient(0, 0, W, H); q.addColorStop(0, "#0b4a63"); q.addColorStop(1, "#06283d"); g2.fillStyle = q; g2.fillRect(0, 0, W, H);
    }
  }
  me.splash = function (x, y, strength) { drops[next] = [x, y, 0, strength]; next = (next + 1) % N; };
  me.start = function () { if (!gl && !g2) init(); if (!raf) { last = performance.now() - 40; raf = requestAnimationFrame(frame); } };
  me.stop = function () { cancelAnimationFrame(raf); raf = 0; };
  me.free = function () { me.stop(); var e = gl && gl.getExtension("WEBGL_lose_context"); if (e) e.loseContext(); };
  cv.addEventListener("webglcontextlost", function (e) { e.preventDefault(); }); cv.addEventListener("webglcontextrestored", init);
  return me;
};
