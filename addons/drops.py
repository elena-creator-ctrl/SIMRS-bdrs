"""Mini karakter tetesan darah di halaman login.

Tiga karakter kecil (sarung tangan & sepatu lab putih) berjalan, berlari, melompat, melambai, dan
merayap di PINGGIR kartu login, jadi tidak menutupi tulisan, input, atau tombol. Dipasang dari
dalam iframe komponen Streamlit tak terlihat; proses login tidak berubah.
"""
from __future__ import annotations

import json

import streamlit.components.v1 as components

# --------------------------------------------------------------------------
# Gambar karakter (viewBox 0 0 60 76). Titik putar dipakai di CSS.
# --------------------------------------------------------------------------
SVG = """
<svg class="axc-svg" viewBox="0 0 60 76" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
<defs>
  <radialGradient id="axcBody" cx=".36" cy=".38" r=".75">
    <stop offset="0" stop-color="#FF7C8E"/><stop offset=".42" stop-color="#EC2445"/>
    <stop offset=".8" stop-color="#C20F31"/><stop offset="1" stop-color="#900823"/></radialGradient>
  <radialGradient id="axcWhite" cx=".35" cy=".3" r=".85">
    <stop offset="0" stop-color="#FFFFFF"/><stop offset=".75" stop-color="#F2F3F6"/><stop offset="1" stop-color="#CFD3DA"/></radialGradient>
</defs>
<g class="axc-legL"><rect x="21" y="58" width="5" height="9" rx="2.5" fill="#C81233"/>
  <path d="M16.5 71.5 q0 -5.5 6 -5.5 h2 q4.5 0 5 4 v1 q0 2 -2.5 2 h-8 q-2.5 0 -2.5 -1.5z" fill="url(#axcWhite)" stroke="#C9CDD4" stroke-width=".5"/>
  <path d="M16.5 72.5 h12.5" stroke="#B5BAC3" stroke-width="1.4" stroke-linecap="round"/></g>
<g class="axc-legR"><rect x="34" y="58" width="5" height="9" rx="2.5" fill="#C81233"/>
  <path d="M43.5 71.5 q0 -5.5 -6 -5.5 h-2 q-4.5 0 -5 4 v1 q0 2 2.5 2 h8 q2.5 0 2.5 -1.5z" fill="url(#axcWhite)" stroke="#C9CDD4" stroke-width=".5"/>
  <path d="M31 72.5 h12.5" stroke="#B5BAC3" stroke-width="1.4" stroke-linecap="round"/></g>
<g class="axc-armL"><path d="M12 45 q-5 2 -7 8" stroke="#D41838" stroke-width="3.6" stroke-linecap="round" fill="none"/>
  <rect x="2" y="51" width="6" height="2.6" rx="1.3" fill="#E6E8EC"/>
  <circle cx="4.6" cy="56" r="3.6" fill="url(#axcWhite)" stroke="#CDD1D8" stroke-width=".4"/>
  <circle cx="1.6" cy="54.4" r="1.4" fill="url(#axcWhite)" stroke="#CDD1D8" stroke-width=".3"/></g>
<g class="axc-body">
  <path d="M30 2 C25 12 9 26 9 43 C9 56 18 64 30 64 C42 64 51 56 51 43 C51 26 35 12 30 2Z" fill="url(#axcBody)"/>
  <ellipse cx="20" cy="29" rx="3.6" ry="8" fill="#fff" opacity=".55" transform="rotate(28 20 29)"/>
  <circle cx="25" cy="18" r="1.6" fill="#fff" opacity=".7"/>
  <ellipse cx="18" cy="49" rx="3.4" ry="2" fill="#FF9AAA" opacity=".6"/>
  <ellipse cx="42" cy="49" rx="3.4" ry="2" fill="#FF9AAA" opacity=".6"/>
  <g class="axc-brows"><path d="M18.5 32 q4 -3 7.5 -1" stroke="#5E0716" stroke-width="1.5" stroke-linecap="round" fill="none"/>
    <path d="M34 31 q3.5 -2 7.5 1" stroke="#5E0716" stroke-width="1.5" stroke-linecap="round" fill="none"/></g>
  <g class="axc-eyes">
    <g class="axc-eyeL"><ellipse cx="23" cy="40" rx="5" ry="5.8" fill="#fff"/>
      <g class="axc-pupil"><circle cx="23" cy="40.6" r="3" fill="#16080B"/><circle cx="21.8" cy="39.2" r="1.1" fill="#fff"/></g></g>
    <g class="axc-eyeR"><ellipse cx="37" cy="40" rx="5" ry="5.8" fill="#fff"/>
      <g class="axc-pupil"><circle cx="37" cy="40.6" r="3" fill="#16080B"/><circle cx="35.8" cy="39.2" r="1.1" fill="#fff"/></g></g>
  </g>
  <g class="axc-happy"><path d="M18.5 41 q4.5 -5 9 0 M32.5 41 q4.5 -5 9 0" stroke="#16080B" stroke-width="1.8" stroke-linecap="round" fill="none"/></g>
  <path class="axc-smile" d="M26 48.5 q4 4 8 0" stroke="#5E0716" stroke-width="1.6" stroke-linecap="round" fill="none"/>
  <g class="axc-open"><path d="M25.5 48 q4.5 7 9 0 q-4.5 1.6 -9 0z" fill="#5E0716"/><ellipse cx="30" cy="51.4" rx="2.3" ry="1.2" fill="#FF7F92"/></g>
  <ellipse class="axc-o" cx="30" cy="50" rx="2.2" ry="2.6" fill="#5E0716"/>
</g>
<g class="axc-armR"><path d="M48 45 q5 2 7 8" stroke="#D41838" stroke-width="3.6" stroke-linecap="round" fill="none"/>
  <rect x="52" y="51" width="6" height="2.6" rx="1.3" fill="#E6E8EC"/>
  <circle cx="55.4" cy="56" r="3.6" fill="url(#axcWhite)" stroke="#CDD1D8" stroke-width=".4"/>
  <circle cx="58.4" cy="54.4" r="1.4" fill="url(#axcWhite)" stroke="#CDD1D8" stroke-width=".3"/></g>
</svg>
"""

CSS = """
#axc-world { position:fixed; inset:0; pointer-events:none; z-index:20; overflow:hidden; }
.axc { position:absolute; left:0; top:0; transform-origin:50% 100%; will-change:transform; }
.axc .axc-flip, .axc .axc-jmp, .axc .axc-bob { position:absolute; inset:0; transform-origin:50% 100%; }
.axc .axc-flip { transition: transform .2s ease; }
.axc.face-l .axc-flip { transform: scaleX(-1); }
.axc .axc-jmp { transition: transform .25s ease; }
.axc .axc-svg { width:100%; height:100%; overflow:visible; filter: drop-shadow(0 3px 4px rgba(150,10,35,.28)); }
.axc .axc-svg * { transform-box: view-box; }
.axc .axc-bob { animation: axcIdle 1.5s ease-in-out var(--dl) infinite; }
.axc .axc-legL { transform-origin: 23.5px 59px; } .axc .axc-legR { transform-origin: 36.5px 59px; }
.axc .axc-armL { transform-origin: 12px 45px; animation: axcArmL 1.5s ease-in-out var(--dl) infinite; }
.axc .axc-armR { transform-origin: 48px 45px; animation: axcArmR 1.5s ease-in-out var(--dl) infinite; }
.axc .axc-eyeL { transform-origin: 23px 40px; } .axc .axc-eyeR { transform-origin: 37px 40px; }
.axc .axc-eyes > g { animation: axcBlink var(--bk) linear var(--dl) infinite; }
.axc .axc-pupil { transition: transform .15s ease-out; }
.axc .axc-happy, .axc .axc-open, .axc .axc-o { opacity:0; }
.axc .axc-brows { transition: transform .2s; }
/* ekspresi */
.axc.happy .axc-eyes, .axc.happy .axc-smile { opacity:0; } .axc.happy .axc-happy, .axc.happy .axc-open { opacity:1; }
.axc.wow .axc-smile { opacity:0; } .axc.wow .axc-o { opacity:1; } .axc.wow .axc-brows { transform: translateY(-2.5px); }
.axc.grin .axc-smile { opacity:0; } .axc.grin .axc-open { opacity:1; }
/* berjalan & berlari */
.axc.walk .axc-bob { animation: axcStep .52s ease-in-out infinite; }
.axc.walk .axc-legL { animation: axcLeg .52s ease-in-out infinite alternate; }
.axc.walk .axc-legR { animation: axcLeg .52s ease-in-out infinite alternate-reverse; }
.axc.walk .axc-armL { animation: axcSwing .52s ease-in-out infinite alternate-reverse; }
.axc.walk .axc-armR { animation: axcSwing .52s ease-in-out infinite alternate; }
.axc.run .axc-bob { animation: axcStep .3s ease-in-out infinite; }
.axc.run .axc-jmp { transform: rotate(8deg); }
.axc.run .axc-legL { animation: axcLegRun .3s ease-in-out infinite alternate; }
.axc.run .axc-legR { animation: axcLegRun .3s ease-in-out infinite alternate-reverse; }
.axc.run .axc-armL { animation: axcSwingRun .3s ease-in-out infinite alternate-reverse; }
.axc.run .axc-armR { animation: axcSwingRun .3s ease-in-out infinite alternate; }
/* melambai, melompat, muncul/hilang */
.axc.wave .axc-armR { animation: axcWave .8s ease-in-out infinite; }
.axc.jump .axc-jmp { animation: axcJump .7s cubic-bezier(.3,.7,.4,1) 1; }
.axc.jump .axc-armL { animation:none; transform: rotate(55deg); }
.axc.jump .axc-armR { animation:none; transform: rotate(-55deg); }
.axc .axc-pop { position:absolute; inset:0; transform-origin:50% 100%; transition: transform .35s cubic-bezier(.3,1.6,.5,1), opacity .3s; }

@keyframes axcIdle { 0%,100% { transform: translateY(0) scale(1.03,.97); } 50% { transform: translateY(-3px) scale(.98,1.02); } }
@keyframes axcStep { 0%,100% { transform: translateY(0); } 50% { transform: translateY(-3px); } }
@keyframes axcLeg { from { transform: rotate(-24deg); } to { transform: rotate(24deg); } }
@keyframes axcLegRun { from { transform: rotate(-38deg); } to { transform: rotate(38deg); } }
@keyframes axcArmL { 0%,100% { transform: rotate(-6deg); } 50% { transform: rotate(10deg); } }
@keyframes axcArmR { 0%,100% { transform: rotate(6deg); } 50% { transform: rotate(-10deg); } }
@keyframes axcSwing { from { transform: rotate(-26deg); } to { transform: rotate(26deg); } }
@keyframes axcSwingRun { from { transform: rotate(-42deg); } to { transform: rotate(42deg); } }
@keyframes axcWave { 0%,100% { transform: rotate(-125deg); } 25% { transform: rotate(-155deg); }
  50% { transform: rotate(-120deg); } 75% { transform: rotate(-152deg); } }
@keyframes axcBlink { 0%,93%,100% { transform: scaleY(1); } 95.5% { transform: scaleY(.1); } }
@keyframes axcJump { 0% { transform: translateY(0) scale(1.1,.88); } 40% { transform: translateY(-22px) scale(.94,1.08); }
  80% { transform: translateY(0) scale(1.08,.9); } 100% { transform: none; } }
@media (prefers-reduced-motion: reduce) { #axc-world { display:none; } }
"""

# --------------------------------------------------------------------------
# Perilaku setiap karakter: menempel di pinggir sebuah kartu (atas / kanan / bawah / kiri),
# bergerak di sepanjang pinggir itu dengan jadwal acak sendiri-sendiri.
# --------------------------------------------------------------------------
JS = r"""
(function () {
  var P = window.parent, D = P.document;
  if (P.matchMedia && P.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  if (!D.getElementById('axc-style')) {
    var st = D.createElement('style'); st.id = 'axc-style'; st.textContent = __CSS__; D.head.appendChild(st);
  }
  var old = D.getElementById('axc-world'); if (old) old.remove();
  var world = D.createElement('div'); world.id = 'axc-world'; world.setAttribute('aria-hidden', 'true');
  D.body.appendChild(world);

  var SVG = __SVG__;
  var EDGE_ANGLE = { top: 0, right: 90, bottom: 180, left: -90 };
  var rnd = function (a, b) { return a + Math.random() * (b - a); };
  var pick = function (arr) { return arr[Math.floor(Math.random() * arr.length)]; };
  function q(sel) { return D.querySelector(sel); }
  var TARGET = { login: function () { return q('div.st-key-login_card'); }, hero: function () { return q('.login-hero'); } };

  // ruang kosong di luar pinggir sebuah kartu (agar karakter tidak menutupi konten lain)
  function freeSpace(rect, edge) {
    var vw = P.innerWidth, vh = P.innerHeight;
    var other = [TARGET.login(), TARGET.hero()].filter(Boolean).map(function (e) { return e.getBoundingClientRect(); })
      .filter(function (r) { return Math.abs(r.top - rect.top) > 1 || Math.abs(r.left - rect.left) > 1; });
    var space = edge === 'top' ? rect.top : edge === 'bottom' ? vh - rect.bottom : edge === 'left' ? rect.left : vw - rect.right;
    other.forEach(function (o) {
      if (edge === 'top' && o.bottom <= rect.top + 1 && o.right > rect.left && o.left < rect.right) space = Math.min(space, rect.top - o.bottom);
      if (edge === 'bottom' && o.top >= rect.bottom - 1 && o.right > rect.left && o.left < rect.right) space = Math.min(space, o.top - rect.bottom);
      if (edge === 'left' && o.right <= rect.left + 1 && o.bottom > rect.top && o.top < rect.bottom) space = Math.min(space, rect.left - o.right);
      if (edge === 'right' && o.left >= rect.right - 1 && o.bottom > rect.top && o.top < rect.bottom) space = Math.min(space, o.left - rect.right);
    });
    if (edge === 'top' && rect.top < 0) space = 0;
    return space;
  }

  function Drop(cfg) {
    var el = D.createElement('div'); el.className = 'axc';
    el.style.setProperty('--dl', '-' + rnd(0, 1.5).toFixed(2) + 's');
    el.style.setProperty('--bk', rnd(3.2, 5.8).toFixed(2) + 's');
    el.innerHTML = '<div class="axc-pop"><div class="axc-flip"><div class="axc-jmp"><div class="axc-bob">' + SVG + '</div></div></div></div>';
    world.appendChild(el);
    this.el = el; this.cfg = cfg; this.edge = cfg.edge; this.target = cfg.target;
    this.s = null; this.goal = null; this.mode = 'idle'; this.dir = 1; this.wait = rnd(.3, 1.6);
    this.size = cfg.size; this.busy = 0;
  }
  Drop.prototype.setClass = function (name, on) { this.el.classList.toggle(name, !!on); };
  Drop.prototype.mood = function (m) {
    var e = this.el; ['happy', 'wow', 'grin'].forEach(function (k) { e.classList.remove(k); });
    if (m) e.classList.add(m);
  };
  Drop.prototype.range = function (len) {
    var r = this.cfg.range || [.08, .92]; var lo = len * r[0], hi = len * r[1];
    if (this.edge === 'left' || this.edge === 'right') { hi = Math.min(hi, this.cfg.maxLen || 420); }
    return [lo, Math.max(lo + 10, hi)];
  };
  Drop.prototype.act = function (name, sec, mood) {
    var self = this; this.setClass(name, true); this.mood(mood); this.busy = sec;
    setTimeout(function () { self.setClass(name, false); }, sec * 1000);
  };
  Drop.prototype.decide = function (len) {
    var rg = this.range(len), r = Math.random(), c = this.cfg;
    this.mood(Math.random() < .25 ? pick(['wow', 'grin', null]) : null);
    if (r < (c.walky || .55)) {
      this.goal = rnd(rg[0], rg[1]); this.mode = Math.random() < (c.runny || .25) ? 'run' : 'walk';
      if (this.mode === 'run') this.mood(Math.random() < .5 ? 'happy' : 'grin');
    } else if (r < .75) { this.act('wave', rnd(1.6, 2.6), 'happy'); this.wait = rnd(.4, 1); }
    else if (r < .9) { this.act('jump', .72, 'happy'); this.wait = rnd(.5, 1.2); }
    else { this.wait = rnd(1.2, 3); }
  };
  Drop.prototype.place = function (rect, scale) {
    var len = (this.edge === 'top' || this.edge === 'bottom') ? rect.width : rect.height;
    var w = this.size * .8 * scale, h = this.size * scale, s = this.s, x, y;
    if (this.edge === 'top') { x = rect.left + s; y = rect.top; }
    else if (this.edge === 'bottom') { x = rect.left + s; y = rect.bottom; }
    else if (this.edge === 'left') { x = rect.left; y = rect.top + s; }
    else { x = rect.right; y = rect.top + s; }
    this.el.style.width = w + 'px'; this.el.style.height = h + 'px';
    this.el.style.transform = 'translate(' + (x - w / 2).toFixed(1) + 'px,' + (y - h).toFixed(1) + 'px) rotate(' + EDGE_ANGLE[this.edge] + 'deg)';
    return len;
  };
  Drop.prototype.step = function (dt, scale) {
    var t = this.target(); if (!t) { this.el.style.display = 'none'; return; }
    var rect = t.getBoundingClientRect(), len = (this.edge === 'top' || this.edge === 'bottom') ? rect.width : rect.height;
    var fits = freeSpace(rect, this.edge) >= this.size * scale + 6 && rect.width > 0;
    var onScreen = rect.bottom > -40 && rect.top < P.innerHeight + 40;
    this.el.style.display = fits && onScreen ? '' : 'none';
    if (this.s === null) { var rg0 = this.range(len); this.s = rnd(rg0[0], rg0[1]); }
    if (this.busy > 0) { this.busy -= dt; }
    else if (this.mode === 'walk' || this.mode === 'run') {
      var speed = (this.mode === 'run' ? 78 : 30) * scale * (this.size / 40), d = this.goal - this.s;
      this.dir = d >= 0 ? 1 : -1;
      if (Math.abs(d) <= speed * dt) { this.s = this.goal; this.mode = 'idle'; this.wait = rnd(.6, 2.4);
        if (Math.random() < .3) this.mood(pick(['wow', 'happy', null])); }
      else this.s += this.dir * speed * dt;
    } else if ((this.wait -= dt) <= 0) { this.cfg.decide ? this.cfg.decide.call(this, len) : this.decide(len); }
    this.setClass('walk', this.mode === 'walk' && this.busy <= 0);
    this.setClass('run', this.mode === 'run' && this.busy <= 0);
    var flipBase = (this.edge === 'bottom' || this.edge === 'left') ? -1 : 1;
    this.setClass('face-l', this.dir * flipBase < 0);
    this.place(rect, scale);
  };

  var L = TARGET.login, H = TARGET.hero;
  var cast = [
    new Drop({ target: L, edge: 'top', size: 52, range: [.04, .5], walky: .55, runny: .15 }),          // dekat tulisan "Masuk"
    new Drop({ target: H, edge: 'top', size: 46, range: [.06, .94], walky: .7, runny: .45 }),          // lari kecil di atas panel kiri
    new Drop({ target: L, edge: 'right', size: 42, range: [.05, 1], maxLen: 460, walky: .65, runny: .1 }), // merayap di sisi kartu login
  ];

  // mata semua karakter mengikuti kursor
  var mouse = null;
  function onMove(e) { mouse = [e.clientX, e.clientY]; }
  function look() {
    if (!mouse) return;
    cast.forEach(function (c) {
      if (c.el.style.display === 'none') return;
      var r = c.el.getBoundingClientRect(), cx = r.left + r.width / 2, cy = r.top + r.height / 2;
      var a = -EDGE_ANGLE[c.edge] * Math.PI / 180, dx = mouse[0] - cx, dy = mouse[1] - cy;
      var lx = dx * Math.cos(a) - dy * Math.sin(a), ly = dx * Math.sin(a) + dy * Math.cos(a);
      if (c.el.classList.contains('face-l')) lx = -lx;
      var d = Math.hypot(lx, ly) || 1, k = Math.min(1, d / 120);
      var t = 'translate(' + (lx / d * 1.8 * k).toFixed(2) + 'px,' + (ly / d * 1.9 * k).toFixed(2) + 'px)';
      c.el.querySelectorAll('.axc-pupil').forEach(function (p) { p.style.transform = t; });
    });
  }
  // interaksi: mengetik di form -> karakter dekat "Masuk" melambai; klik tombol -> semua melompat senang
  function onFocus(e) { if (e.target && e.target.tagName === 'INPUT') cast[0].act('wave', 2, 'happy'); }
  function onClick(e) {
    var b = e.target && e.target.closest && e.target.closest('button'); if (!b) return;
    cast.forEach(function (c, i) { setTimeout(function () { c.act('jump', .72, 'happy'); }, i * 90); });
  }
  D.addEventListener('mousemove', onMove, { passive: true });
  D.addEventListener('focusin', onFocus);
  D.addEventListener('click', onClick, true);

  var last = performance.now(), lookT = 0, alive = true;
  function frame(now) {
    if (!alive) return;
    if (!D.body.contains(world)) { cleanup(); return; }
    var dt = Math.min(.1, (now - last) / 1000); last = now;
    var scale = P.innerWidth < 640 ? .72 : 1;
    cast.forEach(function (c) { c.step(dt, scale); });
    if ((lookT += dt) > .08) { lookT = 0; look(); }
    P.requestAnimationFrame(frame);
  }
  function cleanup() {
    alive = false; D.removeEventListener('mousemove', onMove); D.removeEventListener('focusin', onFocus);
    D.removeEventListener('click', onClick, true); if (world.parentNode) world.remove();
  }
  window.addEventListener('pagehide', cleanup);
  P.requestAnimationFrame(frame);
})();
"""


def render() -> None:
    """Pasang dunia kecil karakter tetesan darah (hanya dipanggil di halaman login)."""
    script = JS.replace("__CSS__", json.dumps(CSS)).replace("__SVG__", json.dumps(" ".join(SVG.split())))
    components.html(f"<!-- axDrops --><script>{script}</script>", height=0)
