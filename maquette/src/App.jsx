import React from 'react';
import * as d3 from 'd3';
import * as topojson from 'topojson-client';
import world from 'world-atlas/countries-110m.json';
import { ROWS, DERNIER_RELEVE, nomPays, regionDe, ISO } from './data/signals.js';
import Fiche from './components/Fiche.jsx';
import { norm, astraSearch, AUDS, briefOf, COL_T, COL_B } from './lib/demo.js';
import { fmtMois, fmtJour, fmtScore, nettete, SERRE } from './lib/format.js';

// Adresse de l'API (ex. http://127.0.0.1:8001), donnée au build : VITE_API_URL=… npm run dev.
// Sans adresse, ASTRA reste en démonstration par mots-clés.
const API = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '');
const BONJOUR = API ? 'Bonjour, je suis ASTRA. Je réponds à partir des données de Forecastro. Que veux-tu savoir ?'
  : 'Bonjour, je suis ASTRA, en version de démonstration : je réponds par mots-clés. Que puis-je faire pour toi ?';

export default class App extends React.Component {
  constructor(props) {
    super(props);
    this.state = { sel: null, menuOpen: false, chatOpen: true, followed: {}, watched: {}, msgs: [{ ai: true, user: false, text: 'Bonjour, je suis ASTRA, en version de démonstration : je réponds par mots-clés. Que puis-je faire pour toi ?' }], draft: '', showT: true, showB: true, filterOpen: false, brief: null, focus: null, cat: 'all', minForce: 0, hover: null, pays: null, toast: '', busy: false };
    this.rot = [-12.5, -36, 0];
    this.plat = 0; // 0 = globe, 1 = carte plate
    this.zoom = 1;
    this.applyScreen(new URLSearchParams(window.location.search).get('screen') || this.props.screen || 'accueil');
    this.hits = [];
    this.lastInteract = 0;
    this.setWrap = (el) => { this.wrapEl = el; };
    this.setGlobe = (el) => { this.globeEl = el; };
    this.setOrb = (el) => { this.orbEl = el; };
    this.setOrb2 = (el) => { this.orb2El = el; };
    this.tick = this.tick.bind(this);
  }

  applyScreen(scr) {
    const st = this.state, find = (n) => ROWS.findIndex((r) => r.n === n);
    const aim = (i, z) => { const r = ROWS[i]; if (!r || r.lon == null) return; this.rot = [-11, 0, 0]; this.plat = 1; this.lastInteract = 1e12; };
    const bbl = find('Banana bread latte'), dot = find('Dot cake');
    if (scr === 'signal') { st.sel = bbl; aim(bbl, 1.8); }
    if (scr === 'filtres') { st.filterOpen = true; st.cat = 'Aliment'; }
    if (scr === 'brief') { st.sel = bbl; aim(bbl, 1.8); st.brief = { aud: 'mgmt', loading: false }; }
    if (scr === 'suivis') {
      st.menuOpen = true;
      ROWS.forEach((r) => { st.followed[r.n] = true; });
      st.watched[ROWS[bbl].n] = true;
    }
    if (scr === 'replie') { st.chatOpen = false; st.sel = dot; aim(dot, 1.8); }
    this.pendingAsk = scr === 'recherche' ? 'Montre-moi les tendances' : scr === 'veille' ? 'Fais une veille sur Dot cake' : null;
    if (scr === 'veille') { st.sel = dot; aim(dot, 1.8); }
  }

  componentDidMount() {
    if (this.pendingAsk) { const q = this.pendingAsk; this.pendingAsk = null; setTimeout(() => this.send(q), 400); }
    const topo = topojson;
    if (!d3 || !topo || !this.globeEl) return;
    // Une sphère dont la courbure passe de 1 (globe) à 0 (carte plate) : elle se déroule.
    const DEMI = Math.PI / 2, borne = (x, m) => Math.max(-m, Math.min(m, x)), courbe = () => Math.max(1e-4, 1 - this.plat);
    const brut = (l, p) => { const c = courbe(); return [Math.sin(borne(l * c, DEMI)) * Math.cos(p * c) / c, Math.sin(p * c) / c]; };
    brut.invert = (x, y) => { const c = courbe(), p = Math.asin(borne(y * c, 1)) / c; return [Math.asin(borne(x * c / Math.cos(p * c), 1)) / c, p]; };
    this.proj = d3.geoProjection(brut).precision(0.6);
    this.grat = d3.geoGraticule10();
    Promise.resolve(world).then((w) => {
      this.land = topo.feature(w, w.objects.countries);
      this.parId = new Map(this.land.features.map((f) => [f.id, f]));
      this.borders = topo.mesh(w, w.objects.countries, (a, b) => a !== b);
      this.buildDots();
    }).catch(() => {});
    const c = this.globeEl;
    this.onDown = (e) => { if (this.state.filterOpen) this.setState({ filterOpen: false }); if (this.hoverI != null) { this.hoverI = null; this.setState({ hover: null }); } this.drag = { x: e.clientX, y: e.clientY, rot: this.rot.slice(), moved: false }; this.anim = null; this.lastInteract = performance.now(); c.style.cursor = 'grabbing'; try { c.setPointerCapture(e.pointerId); } catch (err) {} };
    this.onMove = (e) => {
      if (this.drag && this.state.sel != null) {
        if (Math.abs(e.clientX - this.drag.x) + Math.abs(e.clientY - this.drag.y) > 4) this.drag.moved = true;
      } else if (this.drag) {
        const dx = e.clientX - this.drag.x, dy = e.clientY - this.drag.y;
        if (Math.abs(dx) + Math.abs(dy) > 4) this.drag.moved = true;
        const k = 0.28 / this.zoom;
        this.rot = [this.drag.rot[0] + dx * k, Math.max(-80, Math.min(80, this.drag.rot[1] - dy * k)), 0];
        this.lastInteract = performance.now();
      } else {
        const h = this.hitAt(e);
        c.style.cursor = h != null ? 'pointer' : 'grab';
        if (h !== this.hoverI) {
          this.hoverI = h;
          if (h == null) this.setState({ hover: null });
          else { const hp = this.hits.find((k) => k.i === h); this.setState({ hover: { i: h, x: Math.round(hp.x + 16), y: Math.round(hp.y - 20) } }); }
        }
        if (h != null) this.lastInteract = performance.now();
        this.survolPays(h == null ? e : null);
      }
    };
    this.onUp = (e) => {
      if (this.drag && !this.drag.moved) this.clickAt(e);
      this.drag = null; c.style.cursor = 'grab';
    };
    this.onWheel = (e) => {
      e.preventDefault(); if (this.state.sel != null || this.plat > 0) return; this.anim = null; if (this.hoverI != null) { this.hoverI = null; this.setState({ hover: null }); }
      const f = Math.exp(-e.deltaY * 0.0015), nz = Math.max(0.7, Math.min(8, this.zoom * f));
      if (nz > this.zoom && this.proj) {
        const rc = c.getBoundingClientRect(), g = this.proj.invert([e.clientX - rc.left, e.clientY - rc.top]);
        if (g && !isNaN(g[0])) {
          const k = Math.min(0.35, (nz / this.zoom - 1) * 1.2);
          let d0 = -g[0] - this.rot[0]; d0 = ((d0 + 540) % 360) - 180;
          this.rot = [this.rot[0] + d0 * k, Math.max(-80, Math.min(80, this.rot[1] + (-g[1] - this.rot[1]) * k)), 0];
        }
      }
      this.zoom = nz; this.lastInteract = performance.now();
    };
    c.addEventListener('pointerdown', this.onDown);
    c.addEventListener('pointermove', this.onMove);
    c.addEventListener('pointerup', this.onUp);
    c.addEventListener('pointercancel', this.onUp);
    this.onLeave = () => { this.survolPays(null); if (this.hoverI != null) { this.hoverI = null; this.setState({ hover: null }); } };
    c.addEventListener('pointerleave', this.onLeave);
    c.addEventListener('wheel', this.onWheel, { passive: false });
    this.ro = new ResizeObserver(() => this.resize());
    if (this.wrapEl) this.ro.observe(this.wrapEl);
    this.resize();
    this.prevT = performance.now();
    this.raf = requestAnimationFrame(this.tick);
  }

  buildDots() {
    const feats = this.land.features.map((f) => ({ f, b: d3.geoBounds(f) }));
    const cand = [];
    for (let lat = -58; lat <= 80; lat += 1.7) {
      const step = 1.7 / Math.max(0.25, Math.cos(lat * Math.PI / 180));
      for (let lon = -180; lon < 180; lon += step) cand.push([lon + ((lat * 7) % 1.7), lat]);
    }
    const dots = []; let k = 0;
    const run = () => {
      const end = Math.min(cand.length, k + 1500);
      for (; k < end; k++) {
        const p = cand[k];
        for (const it of feats) {
          const b = it.b; if (p[1] < b[0][1] || p[1] > b[1][1]) continue;
          if (b[0][0] <= b[1][0] && (p[0] < b[0][0] || p[0] > b[1][0])) continue;
          if (d3.geoContains(it.f, p)) { dots.push(p); break; }
        }
      }
      this.dots = dots.slice();
      if (k < cand.length) this.dotT = setTimeout(run, 0);
    };
    run();
  }

  componentWillUnmount() {
    clearTimeout(this.dotT);
    cancelAnimationFrame(this.raf);
    if (this.ro) this.ro.disconnect();
    clearTimeout(this.toastTimer);
    const c = this.globeEl;
    if (c) { c.removeEventListener('pointerdown', this.onDown); c.removeEventListener('pointermove', this.onMove); c.removeEventListener('pointerup', this.onUp); c.removeEventListener('pointercancel', this.onUp); c.removeEventListener('wheel', this.onWheel); }
  }

  resize() {
    const c = this.globeEl, w = this.wrapEl;
    if (!c || !w) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    this.cw = w.clientWidth; this.ch = w.clientHeight; this.dpr = dpr;
    c.width = Math.round(this.cw * dpr); c.height = Math.round(this.ch * dpr);
  }

  clickAt(e) {
    const r = this.globeEl.getBoundingClientRect();
    const x = e.clientX - r.left, y = e.clientY - r.top;
    const near = this.hits.filter((h) => Math.hypot(h.x - x, h.y - y) < 22);
    if (!near.length) return;
    if (near.length > 1 && this.zoom < 7.5 && this.plat === 0) {
      const pts = near.map((h) => ROWS[h.i]);
      const lon = pts.reduce((a, p) => a + p.lon, 0) / pts.length, lat = pts.reduce((a, p) => a + p.lat, 0) / pts.length;
      this.flyTo(lon, lat, Math.min(8, Math.max(this.zoom * 2.4, 3)));
      return;
    }
    let best = near[0], bd = 1e9;
    for (const h of near) { const d = Math.hypot(h.x - x, h.y - y); if (d < bd) { bd = d; best = h; } }
    this.select(best.i);
  }

  // plat : 1 = carte plate, 0 = globe
  flyTo(lon, lat, z, plat = 0) {
    const calme = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    this.anim = { from: this.rot.slice(), to: plat ? [-11, 0, 0] : [-lon, Math.max(-70, Math.min(70, -lat)), 0], zFrom: this.zoom, zTo: z, pFrom: this.plat, pTo: plat, start: performance.now(), dur: calme ? 1 : this.plat === plat && plat ? 1 : 1400 };
    this.lastInteract = performance.now();
  }

  versGlobe() {
    const r = this.state.sel != null ? ROWS[this.state.sel] : null;
    this.setState({ sel: null, pays: null });
    this.flyTo(r && r.lon != null ? r.lon : 12, r && r.lon != null ? r.lat : 20, 1, 0);
  }

  // Pays sous la souris, sur la carte plate seulement
  survolPays(e) {
    let pays = null;
    if (e && this.state.sel != null && this.plat === 1 && this.land) {
      const rc = this.globeEl.getBoundingClientRect(), x = e.clientX - rc.left, y = e.clientY - rc.top, g = this.proj.invert([x, y]);
      const f = g && !isNaN(g[0]) && Math.abs(g[1]) <= 90 ? this.land.features.find((k) => d3.geoContains(k, g)) : null;
      const reg = f && (this.chaleur().get(f.id) || null);
      if (f) pays = { id: f.id, nom: reg ? nomPays(reg.iso, reg.region) : f.properties.name, interet: reg ? reg.interet : null, x: Math.round(x + 14), y: Math.round(y + 14) };
    }
    const a = this.state.pays;
    if ((a && a.id) !== (pays && pays.id) || (pays && (Math.abs(a.x - pays.x) > 3 || Math.abs(a.y - pays.y) > 3))) this.setState({ pays });
  }

  // Intérêt Google par pays du signal ouvert : id du pays -> {region, iso, interet}
  chaleur() {
    const r = this.state.sel != null ? ROWS[this.state.sel] : null;
    if (this._chI !== this.state.sel) {
      this._chI = this.state.sel;
      const g = r && r.d.veille ? r.d.veille.kpis.google_trends.regions || [] : [];
      this._ch = new Map(g.filter((k) => ISO[k.iso]).map((k) => [ISO[k.iso], k]));
    }
    return this._ch;
  }

  zoomBy(f) {
    this.anim = { from: this.rot.slice(), to: this.rot.slice(), zFrom: this.zoom, pTo: null, zTo: Math.max(0.7, Math.min(8, this.zoom * f)), start: performance.now(), dur: 450 };
    this.lastInteract = performance.now();
  }

  hitAt(e) {
    const r = this.globeEl.getBoundingClientRect();
    const x = e.clientX - r.left, y = e.clientY - r.top;
    let best = null, bd = 18;
    for (const h of this.hits) { const d = Math.hypot(h.x - x, h.y - y); if (d < bd) { bd = d; best = h.i; } }
    return best;
  }

  passe(r) { const s = this.state; return (s.cat === 'all' || s.cat === r.fam) && r.force >= s.minForce; }

  visibleRows() {
    const s = this.state;
    return ROWS.filter((r) => (r.v === 'T' ? s.showT : s.showB) && this.passe(r));
  }

  select(i) {
    const r = ROWS[i];
    this.setState({ sel: i, pays: null });
    this.dernier = i;
    this.flyTo(0, 0, 1, 1);
  }

  pickAud(a) {
    clearTimeout(this.briefT);
    this.setState({ brief: { aud: a, loading: true } });
    this.briefT = setTimeout(() => this.setState((st) => (st.brief ? { brief: { ...st.brief, loading: false } } : null)), 1100);
  }

  copyBrief() {
    const s = this.state; if (!s.brief || !s.brief.aud || s.sel == null) return;
    const r = ROWS[s.sel], a = AUDS.find((x) => x.id === s.brief.aud);
    const txt = 'Brief ' + a.label + ' · ' + r.n + '\n\n' + briefOf(r, a.id).map((sec) => sec.h + '\n' + sec.items.map((it) => '- ' + it.t).join('\n')).join('\n\n');
    try { navigator.clipboard.writeText(txt).then(() => this.showToast('Brief copié'), () => this.showToast('Copie impossible ici')); } catch (e) { this.showToast('Copie impossible ici'); }
  }

  showToast(text) {
    clearTimeout(this.toastTimer);
    this.setState({ toast: text });
    this.toastTimer = setTimeout(() => this.setState({ toast: '' }), 3200);
  }

  activateWatch(i) {
    const n = ROWS[i].n;
    this.setState((s) => ({ watched: { ...s.watched, [n]: true }, followed: { ...s.followed, [n]: true } }));
    this.showToast('Veille activée · ' + n);
  }

  openChat() {
    this.setState((s) => ({ chatOpen: true, msgs: s.msgs.length ? s.msgs : [{ ai: true, user: false, text: 'Bonjour ! Que puis-je faire pour toi ?' }] }));
  }

  send(textArg) {
    const text = (textArg != null ? textArg : this.state.draft).trim();
    if (!text || this.state.busy) return;
    this.setState((s) => ({ msgs: [...s.msgs, { ai: false, user: true, text }], draft: '', busy: true }));
    if (API) return this.askApi(text);
    setTimeout(() => {
      const low = text.toLowerCase();
      let target = ROWS.findIndex((r) => low.includes(r.n.toLowerCase()));
      if (target < 0 && this.state.sel != null) target = this.state.sel;
      let reply, items = [];
      if (/veille|surveill|suis|suivre|suivi/.test(low)) {
        if (target >= 0) {
          const r = ROWS[target];
          if (this.state.watched[r.n]) reply = 'La veille est déjà active sur ' + r.n + '. (Démonstration.)';
          else { this.activateWatch(target); reply = 'C’est fait : veille activée sur ' + r.n + '. (Démonstration : aucune alerte n’est envoyée.)'; }
        } else reply = 'Sur quel signal ? Clique sur un point du globe, puis redemande-moi.';
      } else if (/%|pour ?cent|confiance|s[uû]ret/.test(low)) {
        reply = 'Le modèle ne donne pas de pourcentage, seulement un score : négatif pour une tendance, positif pour un buzz, plus net quand il s’éloigne de 0.';
      } else if (/éviter|eviter/.test(low)) {
        const bz = ROWS.filter((r) => r.v === 'B').sort((a, b) => b.force - a.force);
        if (bz.length) { this.select(bz[0].i); reply = 'Classé buzz par le modèle : ' + bz.map((r) => r.n + ' (score ' + fmtScore(r.score) + ', ' + nettete(r) + ')').join(', ') + '.'; items = bz.map((r) => r.i); }
        else reply = 'Aucun buzz parmi les signaux suivis.';
      } else if (/plus (s[uû]re|nette)|meilleure|top/.test(low) && /tendance/.test(low)) {
        const best = ROWS.filter((r) => r.v === 'T').sort((a, b) => b.force - a.force)[0];
        if (best) { this.select(best.i); reply = 'La tendance la plus nette : ' + best.n + (best.pays ? ' (' + best.pays + ')' : '') + ', score ' + fmtScore(best.score) + '. Je te la montre sur le globe.'; items = [best.i]; }
        else reply = 'Aucune tendance parmi les signaux suivis.';
      } else if (target < 0 || /cherche|trouve|donne|montre|y a-t-il|existe/.test(norm(text))) {
        const S = astraSearch(text);
        if (S.any && S.res.length) {
          this.setState({ focus: S.res.map((r) => r.i) });
          this.select(S.res[0].i);
          reply = S.res.length + (S.res.length > 1 ? ' signaux trouvés' : ' signal trouvé') + (S.crit ? ' (' + S.crit + ')' : '') + '. Mis en évidence sur le globe.';
          items = S.res.map((r) => r.i);
        } else reply = S.any ? 'Aucun signal ne correspond parmi les ' + ROWS.length + ' suivis.' : 'Je suis en démonstration. Essaie : « Montre-moi les tendances » ou « Quels buzz faut-il éviter ? ».';
      } else if (target >= 0) {
        const r = ROWS[target];
        this.select(target);
        reply = r.n + ' : ' + (r.v === 'T' ? 'tendance' : 'buzz') + ' selon le modèle (score ' + fmtScore(r.score) + ', ' + nettete(r) + '). Je l’ai affiché sur le globe.';
      } else reply = 'Je peux lancer une veille sur un signal. Essaie : « Fais une veille sur Dot cake ».';
      this.setState((s) => ({ msgs: [...s.msgs, { ai: true, user: false, text: reply, items }], busy: false }));
    }, 900);
  }

  // ASTRA réel : POST /astra. Réponse {reponse, propositions, actions} ; propositions = boutons.
  askApi(text) {
    const sel = this.state.sel != null ? ROWS[this.state.sel].d.sujet : null;
    const fin = (m) => this.setState((s) => ({ msgs: [...s.msgs, { ai: true, user: false, ...m }], busy: false }));
    fetch(API + '/astra', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ question: text, sujet_ouvert: sel }) })
      .then((r) => r.json().then((j) => ({ ok: r.ok, j })))
      .then(({ ok, j }) => {
        if (!ok) return fin({ text: 'ASTRA ne peut pas répondre pour le moment : ' + (typeof j.detail === 'string' ? j.detail : 'question invalide') + '.' });
        const items = (j.actions || []).filter((a) => a.type === 'ouvrir').map((a) => ROWS.findIndex((r) => norm(r.d.sujet) === norm(a.sujet))).filter((i) => i >= 0);
        if (items.length) this.select(items[0]);
        fin({ text: j.reponse, items, props: j.propositions || [] });
      })
      .catch(() => fin({ text: 'ASTRA est injoignable (API arrêtée ?).' }));
  }

  tick(now) {
    const dt = Math.min(64, now - this.prevT); this.prevT = now;
    const t = now / 1000;
    if (this.anim) {
      const a = this.anim, k = Math.min(1, (now - a.start) / a.dur), e = k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2;
      let d0 = a.to[0] - a.from[0]; d0 = ((d0 + 540) % 360) - 180;
      this.rot = [a.from[0] + d0 * e, a.from[1] + (a.to[1] - a.from[1]) * e, 0];
      if (a.zTo != null) this.zoom = a.zFrom + (a.zTo - a.zFrom) * e;
      if (a.pTo != null) this.plat = k >= 1 ? a.pTo : a.pFrom + (a.pTo - a.pFrom) * e;
      if (k >= 1) this.anim = null;
    } else if (!this.drag && this.state.sel == null && now - this.lastInteract > 2500) {
      this.rot = [this.rot[0] + dt * 0.006, this.rot[1], 0];
    }
    this.drawGlobe(t);
    this.drawOrb(this.orbEl, t);
    if (this.state.chatOpen) this.drawOrb(this.orb2El, t);
    this.raf = requestAnimationFrame(this.tick);
  }

  drawGlobe(t) {
    const c = this.globeEl;
    if (!c || !this.proj || !this.cw) return;
    const ctx = c.getContext('2d'), W = this.cw, H = this.ch;
    ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);
    const cx = W / 2, cy = H / 2 - 22, R = Math.min(W, H - 60) * 0.43 * this.zoom, e = this.plat;
    const plat = Math.min(W * 0.95 / (2 * Math.PI), (H - 120) / Math.PI);
    this.proj.translate([cx, cy]).scale(R + (plat - R) * e).rotate(this.rot);
    const path = d3.geoPath(this.proj, ctx);

    const relief = Math.max(0, 1 - e * 3.5);
    ctx.globalAlpha = relief;
    const atm = ctx.createRadialGradient(cx, cy, R * 0.9, cx, cy, R * 1.28);
    atm.addColorStop(0, 'rgba(217,119,87,0.16)'); atm.addColorStop(0.45, 'rgba(57,135,229,0.06)'); atm.addColorStop(1, 'rgba(57,135,229,0)');
    ctx.fillStyle = atm; ctx.beginPath(); ctx.arc(cx, cy, R * 1.28, 0, Math.PI * 2); ctx.fill();
    const oc = ctx.createRadialGradient(cx - R * 0.35, cy - R * 0.4, R * 0.05, cx, cy, R);
    oc.addColorStop(0, '#2A385F'); oc.addColorStop(0.65, '#222E50'); oc.addColorStop(1, '#19213B');
    ctx.globalAlpha = 1;
    ctx.beginPath(); path({ type: 'Sphere' }); ctx.fillStyle = '#202B4C'; ctx.fill();
    ctx.globalAlpha = relief; ctx.beginPath(); path({ type: 'Sphere' }); ctx.fillStyle = oc; ctx.fill(); ctx.globalAlpha = 1;
    ctx.beginPath(); path(this.grat); ctx.strokeStyle = 'rgba(134,182,239,0.045)'; ctx.lineWidth = 0.6; ctx.stroke();
    if (this.land) {
      ctx.beginPath(); path(this.land); ctx.fillStyle = 'rgba(134,182,239,0.025)'; ctx.fill();
      ctx.save(); ctx.setLineDash([2, 3]); ctx.beginPath(); path(this.land); ctx.strokeStyle = 'rgba(240,239,236,0.22)'; ctx.lineWidth = 0.7; ctx.stroke(); ctx.restore();
    }
    const tourne = d3.geoRotation(this.rot), cb = 1 - e, rad = Math.PI / 180;
    // 1 face à nous, 0 au bord ; sur la carte plate, tout est visible
    const face = (ll) => { const g = tourne(ll); return Math.cos(Math.max(-Math.PI, Math.min(Math.PI, g[0] * rad * cb))) * Math.cos(g[1] * rad * cb); };
    if (this.land && e > 0 && this.state.sel != null) {
      const rs = ROWS[this.state.sel], rgb = rs.v === 'T' ? '134,182,239' : '217,119,87';
      for (const [id, k] of this.chaleur()) {
        const f = this.parId && this.parId.get(id); if (!f) continue;
        ctx.beginPath(); path(f); ctx.fillStyle = 'rgba(' + rgb + ',' + ((0.14 + 0.76 * k.interet / 100) * e).toFixed(3) + ')'; ctx.fill();
        if (this.state.pays && this.state.pays.id === id) { ctx.strokeStyle = 'rgba(240,239,236,0.9)'; ctx.lineWidth = 1.3; ctx.stroke(); }
      }
    }
    if (this.dots) {
      const ds = Math.max(1.1, Math.min(2.6, 1.15 * Math.sqrt(this.zoom)));
      for (const p of this.dots) {
        const fc = face(p);
        if (fc < 0.04) continue;
        const q = this.proj(p); if (!q) continue;
        const a = 0.16 + 0.34 * fc * (1 - 0.6 * e);
        ctx.fillStyle = 'rgba(240,239,236,' + a.toFixed(3) + ')';
        ctx.fillRect(q[0] - ds / 2, q[1] - ds / 2, ds, ds);
      }
    }
    const sh = ctx.createRadialGradient(cx - R * 0.35, cy - R * 0.4, R * 0.2, cx, cy, R * 1.02);
    sh.addColorStop(0, 'rgba(255,255,255,0.03)'); sh.addColorStop(0.7, 'rgba(0,0,0,0)'); sh.addColorStop(1, 'rgba(0,0,0,0.45)');
    ctx.globalAlpha = relief; ctx.beginPath(); path({ type: 'Sphere' }); ctx.fillStyle = sh; ctx.fill(); ctx.globalAlpha = 1;
    ctx.beginPath(); path({ type: 'Sphere' }); ctx.strokeStyle = 'rgba(134,182,239,0.22)'; ctx.lineWidth = 1; ctx.stroke();

    const s = this.state;
    const hits = [];
    if (s.focus) { const fo = new Set(s.focus); this._rows = this.visibleRows().sort((a, b) => fo.has(a.i) - fo.has(b.i)); }
    let label = null;
    for (const r of (s.focus ? this._rows : this.visibleRows())) {
      if (r.lon == null) continue;
      const autre = s.sel != null && s.sel !== r.i; // sur la carte, seul le signal ouvert reste
      if (autre && e >= 0.5) continue;
      const ll = [r.lon, r.lat];
      const fc = face(ll);
      if (fc < 0.04) continue;
      const p = this.proj(ll); if (!p) continue;
      const [x, y] = p, inF = !s.focus || s.focus.includes(r.i), fade = Math.min(1, fc / 0.34) * (inF ? 1 : 0.22) * (autre ? 1 - 2 * e : 1);
      const isT = r.v === 'T', rgb = isT ? '134,182,239' : '217,119,87';
      const base = (4 + Math.min(1.5, r.force) * 1.6) * Math.min(1.6, Math.max(0.85, Math.sqrt(this.zoom)));
      hits.push({ i: r.i, x, y });
      const g = ctx.createRadialGradient(x, y, 0, x, y, base * 5);
      g.addColorStop(0, 'rgba(' + rgb + ',' + (0.4 * fade).toFixed(3) + ')'); g.addColorStop(1, 'rgba(' + rgb + ',0)');
      ctx.fillStyle = g; ctx.beginPath(); ctx.arc(x, y, base * 5, 0, Math.PI * 2); ctx.fill();
      const nRings = isT ? 2 : 1;
      for (let k = 0; k < nRings; k++) {
        const ph = ((t * (isT ? 0.45 : 0.9) + r.i * 0.137 + k * 0.5) % 1);
        ctx.strokeStyle = 'rgba(' + rgb + ',' + ((1 - ph) * 0.65 * fade).toFixed(3) + ')';
        ctx.lineWidth = 1.2; ctx.beginPath(); ctx.arc(x, y, base + ph * (isT ? 20 : 14), 0, Math.PI * 2); ctx.stroke();
      }
      const a = isT ? fade : fade * (0.75 + 0.25 * Math.sin(t * 8 + r.i));
      ctx.fillStyle = 'rgba(' + rgb + ',' + a.toFixed(3) + ')';
      ctx.beginPath();
      if (isT) ctx.arc(x, y, base, 0, Math.PI * 2);
      else { const d = base * 1.25; ctx.moveTo(x, y - d); ctx.lineTo(x + d, y); ctx.lineTo(x, y + d); ctx.lineTo(x - d, y); ctx.closePath(); }
      ctx.fill();
      ctx.fillStyle = 'rgba(25,33,59,' + (0.85 * fade).toFixed(3) + ')'; ctx.beginPath(); ctx.arc(x, y, Math.max(1, base * 0.3), 0, Math.PI * 2); ctx.fill();
      if (s.watched[r.n]) {
        ctx.save(); ctx.setLineDash([3, 4]); ctx.lineDashOffset = -t * 18; ctx.strokeStyle = 'rgba(134,182,239,' + (0.9 * fade).toFixed(3) + ')'; ctx.lineWidth = 1.4;
        ctx.beginPath(); ctx.arc(x, y, base + 9, 0, Math.PI * 2); ctx.stroke(); ctx.restore();
      }
      if (s.sel === r.i) {
        ctx.strokeStyle = 'rgba(240,239,236,0.95)'; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.arc(x, y, base + 5, 0, Math.PI * 2); ctx.stroke();
        label = { x, y, base, n: r.n, c: isT ? 'Tendance' : 'Buzz', col: isT ? '#86B6EF' : '#D97757' };
      }
    }
    this.hits = hits;
    if (label) {
      ctx.font = '600 12px Inter, system-ui, sans-serif';
      const tw = ctx.measureText(label.n).width, cw = ctx.measureText(label.c).width;
      const w = tw + cw + 28, h = 28, rr = 7, bx = Math.min(W - w - 8, label.x + label.base + 12), by = label.y - h - 10;
      ctx.fillStyle = 'rgba(27,36,64,0.95)'; ctx.strokeStyle = 'rgba(225,224,217,0.22)'; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(bx + rr, by); ctx.arcTo(bx + w, by, bx + w, by + h, rr); ctx.arcTo(bx + w, by + h, bx, by + h, rr); ctx.arcTo(bx, by + h, bx, by, rr); ctx.arcTo(bx, by, bx + w, by, rr); ctx.closePath(); ctx.fill(); ctx.stroke();
      ctx.fillStyle = '#F0EFEC'; ctx.fillText(label.n, bx + 10, by + 18);
      ctx.fillStyle = label.col; ctx.fillText(label.c, bx + 18 + tw, by + 18);
    }
  }

  drawOrb(c, t) {
    if (!c) return;
    const S = c.clientWidth; if (!S) return;
    const dpr = this.dpr || 1;
    if (c.width !== Math.round(S * dpr)) { c.width = Math.round(S * dpr); c.height = Math.round(S * dpr); }
    const ctx = c.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, S, S);
    const cx = S / 2, cy = S / 2, R = S * 0.29, sp = this.state.busy ? 2.4 : 1;
    const glow = ctx.createRadialGradient(cx, cy, R * 0.5, cx, cy, R * 1.7);
    glow.addColorStop(0, 'rgba(217,119,87,0.38)'); glow.addColorStop(0.5, 'rgba(57,135,229,0.14)'); glow.addColorStop(1, 'rgba(57,135,229,0)');
    ctx.fillStyle = glow; ctx.beginPath(); ctx.arc(cx, cy, R * 1.7, 0, Math.PI * 2); ctx.fill();
    ctx.beginPath();
    const N = 96;
    for (let k = 0; k <= N; k++) {
      const a = (k / N) * Math.PI * 2;
      const rr = R * (1 + 0.11 * Math.sin(3 * a + t * 1.9 * sp) + 0.07 * Math.sin(5 * a - t * 2.6 * sp) + 0.04 * Math.sin(8 * a + t * 3.4 * sp) + 0.025 * Math.sin(13 * a - t * 4.2 * sp)) * (1 + 0.04 * Math.sin(t * 2.4));
      const x = cx + rr * Math.cos(a), y = cy + rr * Math.sin(a);
      if (k === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    }
    ctx.closePath();
    const fill = ctx.createRadialGradient(cx - R * 0.35, cy - R * 0.4, R * 0.05, cx, cy, R * 1.15);
    fill.addColorStop(0, '#FBF3EC'); fill.addColorStop(0.25, '#F09978'); fill.addColorStop(0.6, '#3987E5'); fill.addColorStop(1, '#19213B');
    ctx.fillStyle = fill; ctx.fill();
    ctx.save(); ctx.clip();
    for (let k = 0; k < 3; k++) {
      ctx.strokeStyle = 'rgba(255,255,255,' + (0.3 - k * 0.08) + ')'; ctx.lineWidth = Math.max(1, S / 80);
      ctx.beginPath(); ctx.ellipse(cx, cy, R * (0.95 - k * 0.18), R * (0.32 + 0.1 * Math.sin(t * 1.4 + k)), t * 0.9 * sp + k * 1.1, 0, Math.PI * 2); ctx.stroke();
    }
    ctx.restore();
  }

  renderVals() {
    const s = this.state;
    const all = this.visibleRows();
    const watchNames = Object.keys(s.watched);
    const mk = (r) => ({
      name: r.n, fam: r.fam, country: r.pays || 'Pays non disponible', serre: r.force < SERRE,
      verdict: r.v === 'T' ? 'Tendance' : 'Buzz',
      color: r.v === 'T' ? COL_T : COL_B,
      pillBg: r.v === 'T' ? 'rgba(134,182,239,0.12)' : 'rgba(217,119,87,0.13)',
      dotRadius: r.v === 'T' ? '50%' : '1px', dotRotate: r.v === 'T' ? 'none' : 'rotate(45deg)'
    });
    let sel = null;
    if (s.sel != null) {
      const r = ROWS[s.sel], enc = encodeURIComponent(r.n);
      const followed = !!s.followed[r.n], watched = !!s.watched[r.n];
      sel = { ...mk(r), d: r.d, region: r.cc ? regionDe(r.cc) : 'Monde', followColor: followed ? '#F09978' : '#F0EFEC', t0: fmtMois(r.t0), dp: fmtJour(r.dp), vv: fmtMois(r.t0, 24), phrase: (r.v === 'T' ? 'Le modèle prévoit que l’intérêt va durer' : 'Le modèle prévoit que l’intérêt va retomber') + (r.force < SERRE ? ', mais de justesse.' : '.'), avertissements: r.d.prediction.avertissements || [],
        curseur: 50 + 50 * Math.max(-1, Math.min(1, r.score / 1.5)),
        followed, watched, notWatched: !watched,
        followLabel: followed ? 'Suivi' : 'Suivre', followFill: followed ? 'currentColor' : 'none',
        followBg: followed ? 'rgba(226,232,240,0.14)' : 'transparent',
        toggleFollow: () => this.setState((st) => { const f = { ...st.followed }; if (f[r.n]) delete f[r.n]; else f[r.n] = true; return { followed: f }; }, () => this.showToast(followed ? 'Suivi arrêté · ' + r.n : 'Suivi · veille prévue le lundi et le jeudi')),
        sources: [
          { label: 'Google Trends : intérêt de recherche', url: 'https://trends.google.com/trends/explore?date=all&q=' + enc }
        ] };
    }
    const hover = s.hover ? { ...mk(ROWS[s.hover.i]), x: s.hover.x, y: s.hover.y } : null;
    const followList = ROWS.filter((r) => s.followed[r.n]).map((r) => ({ ...mk(r), watched: !!s.watched[r.n], pick: () => this.select(r.i) }));
    return {
      setWrap: this.setWrap, setGlobe: this.setGlobe, setOrb: this.setOrb, setOrb2: this.setOrb2,
      astraMode: API ? 'ASTRA connecté à l’API' : 'ASTRA en démonstration',
      astraColor: s.chatOpen ? '#F09978' : '#F0EFEC',
      noSel: !sel, shownCount: all.length,
      topList: ROWS.filter((r) => r.v === 'T').sort((a, b) => b.force - a.force).slice(0, 5).map((r) => ({ ...mk(r), pick: () => this.select(r.i) })),
      askBuzz: () => this.send('Quels buzz faut-il éviter ?'),
      minForce: s.minForce, releve: DERNIER_RELEVE ? fmtJour(DERNIER_RELEVE) : null,
      zoomIn: () => this.zoomBy(1.6), zoomOut: () => this.zoomBy(1 / 1.6),
      zoomReset: () => { if (this.state.sel != null) this.versGlobe(); else this.anim = { from: this.rot.slice(), to: [this.rot[0], -20, 0], zFrom: this.zoom, zTo: 1, start: performance.now(), dur: 900 }; },
      versGlobe: () => this.versGlobe(), pays: s.sel != null ? s.pays : null,
      countT: ROWS.filter((r) => r.v === 'T' && this.passe(r)).length,
      countB: ROWS.filter((r) => r.v === 'B' && this.passe(r)).length,
      countAl: ROWS.filter((r) => r.fam === 'Aliment' && r.force >= s.minForce).length,
      countBo: ROWS.filter((r) => r.fam === 'Boisson' && r.force >= s.minForce).length,
      showT: s.showT, showB: s.showB,
      openBrief: () => this.setState({ brief: { aud: null, loading: false } }),
      closeBrief: () => this.setState({ brief: null }),
      briefOpen: !!s.brief && s.sel != null, briefPick: !!s.brief && !s.brief.aud, briefPickNot: !!(s.brief && s.brief.aud), briefLoading: !!(s.brief && s.brief.aud && s.brief.loading),
      briefReady: !!(s.brief && s.brief.aud && !s.brief.loading),
      briefTitle: s.brief && s.brief.aud ? 'Brief ' + AUDS.find((a) => a.id === s.brief.aud).label : 'Générer un brief',
      auds: AUDS.map((a) => ({ ...a, on: !!(s.brief && s.brief.aud === a.id), pick: () => this.pickAud(a.id) })),
      briefSections: s.brief && s.brief.aud && s.sel != null ? briefOf(ROWS[s.sel], s.brief.aud).map((b, k) => ({ ...b, num: String(k + 1).padStart(2, '0') })) : [],
      copyBrief: () => this.copyBrief(),
      toggleT: () => this.setState((st) => (st.showT && !st.showB ? { showB: true } : { showT: !st.showT })),
      toggleB: () => this.setState((st) => (st.showB && !st.showT ? { showT: true } : { showB: !st.showB })),
      filterOpen: s.filterOpen, toggleFilters: () => this.setState((st) => ({ filterOpen: !st.filterOpen })),
      hasActive: s.cat !== 'all' || s.minForce > 0, activeCount: (s.cat !== 'all' ? 1 : 0) + (s.minForce > 0 ? 1 : 0),
      resetFilters: () => this.setState({ cat: 'all', minForce: 0 }),
      dAl: s.cat === 'Aliment', dBo: s.cat === 'Boisson',
      setAl: () => this.setState((st) => ({ cat: st.cat === 'Aliment' ? 'all' : 'Aliment' })), setBo: () => this.setState((st) => ({ cat: st.cat === 'Boisson' ? 'all' : 'Boisson' })),
      forcePct: (s.minForce / 1.5 * 100).toFixed(0),
      forceLabel: s.minForce === 0 ? 'Tous' : 'à partir de ' + s.minForce.toLocaleString('fr-FR'),
      forceHint: s.minForce === 0 ? 'Tous les signaux sont affichés.' : 'Seuls les verdicts dont le score est à ' + s.minForce.toLocaleString('fr-FR') + ' ou plus de 0.',
      onForce: (e) => this.setState({ minForce: +e.target.value }),
      hasHover: !!hover, hover: hover || {},
      askTop: () => this.send('Quelle est la tendance la plus nette ?'),
      toggleMenu: () => this.setState((st) => ({ menuOpen: !st.menuOpen })),
      toggleChat: () => { if (this.state.chatOpen) this.setState({ chatOpen: false }); else this.openChat(); },
      chatOpen: s.chatOpen, menuOpen: s.menuOpen,
      msgs: s.msgs.map((m) => ({ ...m, hasProps: !!(m.props && m.props.length), propBtns: (m.props || []).map((q) => ({ q, ask: () => this.send(q) })), hasItems: !!(m.items && m.items.length), chips: (m.items || []).map((i) => ({ ...mk(ROWS[i]), pick: () => this.select(i) })) })),
      busy: s.busy, draft: s.draft,
      hasFocus: !!s.focus, focusCount: s.focus ? s.focus.length : 0, clearFocus: () => this.setState({ focus: null }),
      askCoco: () => this.send('Montre-moi les tendances'),
      askConf: () => this.send('Montre-moi les aliments'),
      onDraft: (e) => this.setState({ draft: e.target.value }),
      onDraftKey: (e) => { if (e.key === 'Enter') this.send(); },
      sendDraft: () => this.send(),
      quickWatch: () => { if (this.state.sel != null) this.send('Fais une veille sur ' + ROWS[this.state.sel].n); },
      askWatch: () => { this.openChat(); setTimeout(() => this.send('Fais une veille sur ' + ROWS[this.state.sel].n), 300); },
      hasSel: !!sel, sel: sel || { sources: [] },
      closeSel: () => this.versGlobe(),
      followList, followCount: followList.length, noFollow: followList.length === 0,
      hasWatch: watchNames.length > 0, watchCount: watchNames.length,
      hasToast: !!s.toast, toast: s.toast
    };
  }

  render() {
    const v = this.renderVals();
    return (
      <div style={{ width: "100%", height: "100vh", minHeight: "720px", display: "flex", flexDirection: "column", overflow: "hidden", background: "#19213B", color: "#F0EFEC", fontFamily: "Inter, system-ui, sans-serif", fontSize: "14px", position: "relative" }}>

      <header style={{ height: "64px", flex: "none", display: "flex", alignItems: "center", gap: "16px", padding: "0 20px", borderBottom: "1px solid rgba(225,224,217,0.08)" }}>
      <button className="tr-btn tr-ghost" onClick={v.toggleMenu} aria-label="Ouvrir le menu" style={{ width: "40px", height: "40px", borderRadius: "50%", border: "1px solid rgba(225,224,217,0.14)", background: "transparent", color: "#F0EFEC", display: "flex", alignItems: "center", justifyContent: "center" }}>
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true"><path d="M4 7h16M4 12h10M4 17h16"></path></svg>
      </button>
      <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
      <span style={{ width: "34px", height: "34px", borderRadius: "50%", border: "1px solid rgba(225,224,217,0.2)", display: "flex", alignItems: "center", justifyContent: "center" }}><svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="#F0EFEC" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9"></circle><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"></path></svg></span>
      <span style={{ fontFamily: "Sora, Inter, sans-serif", fontWeight: "700", fontSize: "17px", letterSpacing: "0.6px" }}>FOREC<span style={{ color: "#F09978" }}>ASTRO</span></span>
      </div>
      <div style={{ flex: "1" }}></div>
      <div style={{ display: "flex", alignItems: "center", gap: "8px", padding: "6px 12px", borderRadius: "999px", border: "1px solid rgba(225,224,217,0.1)", fontSize: "12px", color: "#C3C2B7" }}><span style={{ width: "7px", height: "7px", borderRadius: "50%", background: "#F09978", boxShadow: "0 0 10px #D97757", animation: "trPulse 2s infinite" }}></span>{v.releve ? 'Veille du ' + v.releve : 'Aucune veille'}</div>
      <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
      <span style={{ width: "38px", height: "38px", borderRadius: "50%", background: "#F0EFEC", color: "#19213B", fontWeight: "600", fontSize: "12px", display: "flex", alignItems: "center", justifyContent: "center" }}>CMI</span>
      <span style={{ display: "flex", flexDirection: "column", lineHeight: "1.25" }}><span style={{ fontWeight: "600", fontSize: "13px" }}>Manager CMI</span><span style={{ fontSize: "12px", color: "#97958D" }}>Givaudan</span></span>
      </div>
      </header>

      <div style={{ flex: "1", minHeight: "0", display: "flex", overflow: "hidden" }}>

      {v.chatOpen ? (<>
      <aside aria-label="ASTRA, assistant IA" style={{ width: "340px", flex: "none", height: "100%", boxSizing: "border-box", display: "flex", flexDirection: "column", borderRight: "1px solid rgba(225,224,217,0.08)", animation: "trSlideL .28s ease-out", minHeight: "0" }}>
      <div style={{ padding: "22px 22px 16px", display: "flex", flexDirection: "column", gap: "16px" }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
      <span className="tr-kicker" style={{ display: "flex", alignItems: "center", gap: "8px" }}><span style={{ width: "6px", height: "6px", borderRadius: "50%", background: "#F09978" }}></span>ASTRA · Assistant IA</span>
      <button className="tr-btn tr-ghost" onClick={v.toggleChat} aria-label="Replier ASTRA" style={{ width: "34px", height: "34px", borderRadius: "50%", border: "1px solid rgba(225,224,217,0.14)", background: "transparent", color: "#E1E0D9", display: "flex", alignItems: "center", justifyContent: "center" }}><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M15 6l-6 6 6 6"></path></svg></button>
      </div>
      <div style={{ display: "flex", alignItems: "center", gap: "14px" }}>
      <span style={{ position: "relative", width: "88px", height: "88px", flex: "none", margin: "-10px -6px -10px -12px" }}><canvas ref={v.setOrb2} aria-hidden="true" style={{ width: "88px", height: "88px", display: "block" }}></canvas>{v.hasWatch ? (<><span style={{ position: "absolute", top: "10px", right: "8px", minWidth: "20px", height: "20px", padding: "0 6px", boxSizing: "border-box", borderRadius: "10px", background: "#D97757", color: "#FBF3EC", fontSize: "11px", fontWeight: "700", display: "flex", alignItems: "center", justifyContent: "center", boxShadow: "0 0 0 3px #19213B" }}>{v.watchCount}</span></>) : null}</span>
      <div style={{ display: "flex", flexDirection: "column", gap: "4px" }}><span style={{ fontFamily: "Sora, Inter, sans-serif", fontSize: "24px", fontWeight: "600", letterSpacing: "-0.4px" }}>Je suis ASTRA.</span><span style={{ color: "#97958D", fontSize: "13px" }}>Que puis-je faire pour toi ?</span></div>
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
      <button className="tr-btn tr-row" onClick={v.askTop} style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "10px", padding: "12px 14px", borderRadius: "10px", border: "1px solid rgba(225,224,217,0.12)", background: "transparent", color: "#F0EFEC", font: "inherit", fontSize: "13px", fontWeight: "500", textAlign: "left" }}>Quelle est la tendance la plus nette ?<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M9 6l6 6-6 6"></path></svg></button>
      <button className="tr-btn tr-row" onClick={v.askCoco} style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "10px", padding: "12px 14px", borderRadius: "10px", border: "1px solid rgba(225,224,217,0.12)", background: "transparent", color: "#F0EFEC", font: "inherit", fontSize: "13px", fontWeight: "500", textAlign: "left" }}>Montre-moi les tendances<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M9 6l6 6-6 6"></path></svg></button>
      <button className="tr-btn tr-row" onClick={v.askConf} style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "10px", padding: "12px 14px", borderRadius: "10px", border: "1px solid rgba(225,224,217,0.12)", background: "transparent", color: "#F0EFEC", font: "inherit", fontSize: "13px", fontWeight: "500", textAlign: "left" }}>Montre-moi les aliments<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M9 6l6 6-6 6"></path></svg></button>
      <button className="tr-btn tr-row" onClick={v.askBuzz} style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "10px", padding: "12px 14px", borderRadius: "10px", border: "1px solid rgba(225,224,217,0.12)", background: "transparent", color: "#F0EFEC", font: "inherit", fontSize: "13px", fontWeight: "500", textAlign: "left" }}>Quels buzz faut-il éviter ?<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M9 6l6 6-6 6"></path></svg></button>
      {v.hasSel ? (<>
      <button className="tr-btn tr-row" onClick={v.quickWatch} style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "10px", padding: "12px 14px", borderRadius: "10px", border: "1px solid rgba(225,224,217,0.12)", background: "transparent", color: "#F0EFEC", font: "inherit", fontSize: "13px", fontWeight: "500", textAlign: "left" }}>Fais une veille sur {v.sel.name}<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M9 6l6 6-6 6"></path></svg></button>
      </>) : null}
      </div>
      </div>
      <div className="tr-scroll" style={{ flex: "1", minHeight: "0", overflowY: "auto", padding: "4px 22px 16px", display: "flex", flexDirection: "column", gap: "12px" }}>
      {(v.msgs || []).map((m, $index) => (<React.Fragment key={$index}>
      {m.ai ? (<>
      <div style={{ display: "flex", gap: "10px", alignItems: "flex-start", animation: "trFade .2s ease-out" }}><span style={{ width: "26px", height: "26px", flex: "none", borderRadius: "50%", background: "radial-gradient(circle at 35% 30%, #FBF3EC, #F09978 35%, #3987E5 75%, #19213B)" }}></span><div style={{ maxWidth: "85%", display: "flex", flexDirection: "column", gap: "8px" }}><div style={{ padding: "10px 13px", borderRadius: "4px 14px 14px 14px", background: "#2A385F", lineHeight: "1.5", fontSize: "13px", color: "#E1E0D9" }}>{m.text}</div>
      {m.hasItems ? (<><div style={{ display: "flex", flexDirection: "column", gap: "6px" }}>{(m.chips || []).map((c, $index) => (<React.Fragment key={$index}><button className="tr-btn tr-row" onClick={c.pick} style={{ display: "flex", alignItems: "center", gap: "10px", padding: "8px 10px", borderRadius: "10px", border: "1px solid rgba(225,224,217,0.12)", background: "transparent", color: "#F0EFEC", font: "inherit", fontSize: "12px", textAlign: "left" }}><span style={{ width: "7px", height: "7px", flex: "none", borderRadius: c.dotRadius, transform: c.dotRotate, background: c.color }}></span><span style={{ flex: "1", minWidth: "0", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{c.name} · {c.country}</span><span style={{ fontWeight: "600", color: c.color }}>{c.verdict}</span></button></React.Fragment>))}</div></>) : null}
      {m.hasProps ? (<><div style={{ display: "flex", flexDirection: "column", gap: "6px" }}>{m.propBtns.map((p, $i) => (<button key={$i} className="tr-btn tr-row" onClick={p.ask} style={{ padding: "8px 10px", borderRadius: "10px", border: "1px solid rgba(240,153,120,0.45)", background: "transparent", color: "#F0EFEC", font: "inherit", fontSize: "12px", textAlign: "left" }}>{p.q}</button>))}</div></>) : null}
      </div></div>
      </>) : null}
      {m.user ? (<>
      <div style={{ alignSelf: "flex-end", maxWidth: "82%", padding: "10px 13px", borderRadius: "14px 4px 14px 14px", background: "#86B6EF", color: "#19213B", fontWeight: "500", lineHeight: "1.5", fontSize: "13px", animation: "trFade .2s ease-out" }}>{m.text}</div>
      </>) : null}
      </React.Fragment>))}
      {v.busy ? (<>
      <div style={{ display: "flex", gap: "10px", alignItems: "center" }}><span style={{ width: "26px", height: "26px", flex: "none", borderRadius: "50%", background: "radial-gradient(circle at 35% 30%, #FBF3EC, #F09978 35%, #3987E5 75%, #19213B)" }}></span><div style={{ padding: "12px 14px", borderRadius: "14px", background: "#2A385F", display: "flex", gap: "4px" }}><span style={{ width: "6px", height: "6px", borderRadius: "50%", background: "#C3C2B7", animation: "trBlink 1.2s infinite" }}></span><span style={{ width: "6px", height: "6px", borderRadius: "50%", background: "#C3C2B7", animation: "trBlink 1.2s .2s infinite" }}></span><span style={{ width: "6px", height: "6px", borderRadius: "50%", background: "#C3C2B7", animation: "trBlink 1.2s .4s infinite" }}></span></div></div>
      </>) : null}
      </div>
      <div style={{ padding: "14px 22px 20px" }}>
      <div style={{ display: "flex", alignItems: "center", gap: "8px", padding: "6px 6px 6px 16px", borderRadius: "12px", border: "1px solid rgba(225,224,217,0.14)", background: "#202B4C" }}>
      <label style={{ flex: "1", display: "flex" }}><span style={{ position: "absolute", width: "1px", height: "1px", overflow: "hidden", clip: "rect(0 0 0 0)" }}>Message à ASTRA</span>
      <input className="tr-in" value={v.draft} onChange={v.onDraft} onKeyDown={v.onDraftKey} placeholder="Demandez à ASTRA…" style={{ flex: "1", height: "36px", border: "none", outline: "none", background: "transparent", color: "#F0EFEC", font: "inherit", fontSize: "13px" }} /></label>
      <button className="tr-btn tr-lime" onClick={v.sendDraft} aria-label="Envoyer" style={{ width: "38px", height: "38px", borderRadius: "9px", display: "flex", alignItems: "center", justifyContent: "center" }}><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M9 6l6 6-6 6"></path></svg></button>
      </div>
      </div>
      </aside>
      </>) : null}

      <main style={{ flex: "1", minWidth: "0", display: "flex", flexDirection: "column", padding: "26px 30px 18px", gap: "18px" }}>
      <div style={{ display: "flex", alignItems: "flex-end", justifyContent: "space-between", gap: "20px" }}>
      <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
      <span className="tr-kicker">Explorer</span>
      <h1 style={{ margin: "0", fontFamily: "Sora, Inter, sans-serif", fontSize: "44px", fontWeight: "600", letterSpacing: "-1.4px", lineHeight: "1" }}>Buzz ou tendance ?</h1>
      <span style={{ color: "#B4B3A8", fontSize: "14px" }}>Cliquez sur un signal pour savoir s'il va durer.</span>
      </div>

      </div>

      <div style={{ flex: "1", minHeight: "0", position: "relative", borderRadius: "18px", border: "1px solid rgba(225,224,217,0.1)", background: "radial-gradient(ellipse at 55% 45%, rgba(134,182,239,0.07), rgba(25,33,59,0) 62%), #222E50", overflow: "hidden" }}>
      <div ref={v.setWrap} style={{ position: "absolute", inset: "0" }}>
      <canvas ref={v.setGlobe} role="img" aria-label="Globe des signaux : ronds bleus pour les tendances, losanges argile pour les buzz" style={{ display: "block", width: "100%", height: "100%", cursor: "grab", touchAction: "none" }}></canvas>
      </div>

      {v.hasFocus ? (<>
      <div style={{ position: "absolute", top: "14px", left: "14px", zIndex: "5", display: "flex", alignItems: "center", gap: "10px", padding: "6px 6px 6px 14px", borderRadius: "999px", border: "1px solid rgba(217,119,87,0.45)", background: "rgba(30,40,70,0.9)", fontSize: "12px", color: "#F0EFEC", animation: "trFade .2s ease-out" }}><span style={{ width: "7px", height: "7px", borderRadius: "50%", background: "#F09978" }}></span>ASTRA · {v.focusCount} résultat(s) en évidence<button className="tr-btn tr-ghost" onClick={v.clearFocus} style={{ height: "28px", padding: "0 10px", borderRadius: "999px", border: "none", background: "rgba(225,224,217,0.08)", color: "#F0EFEC", font: "inherit", fontSize: "12px" }}>Tout afficher</button></div>
      </>) : null}
      {v.hasHover ? (<>
      <div aria-hidden="true" style={{ position: "absolute", zIndex: "5", left: `${v.hover.x}px`, top: `${v.hover.y}px`, pointerEvents: "none", padding: "10px 12px", borderRadius: "10px", background: "rgba(27,36,64,0.96)", border: "1px solid rgba(225,224,217,0.14)", boxShadow: "0 12px 30px rgba(0,0,0,0.5)", display: "flex", flexDirection: "column", gap: "4px", minWidth: "160px", animation: "trFade .12s ease-out" }}>
      <span style={{ fontWeight: "600" }}>{v.hover.name}</span>
      <span style={{ display: "flex", alignItems: "center", gap: "6px", fontSize: "12px", color: v.hover.color }}><span style={{ width: "7px", height: "7px", borderRadius: v.hover.dotRadius, transform: v.hover.dotRotate, background: v.hover.color }}></span>{v.hover.verdict}{v.hover.serre ? ', de justesse' : ''}</span>
      <span style={{ fontSize: "12px", color: "#97958D" }}>{v.hover.fam} · {v.hover.country}</span>
      </div>
      </>) : null}

      {v.hasSel ? (<>
      <button className="tr-btn" onClick={v.versGlobe} style={{ position: "absolute", top: "14px", right: "14px", zIndex: "5", height: "36px", padding: "0 14px", borderRadius: "999px", border: "1px solid rgba(225,224,217,0.16)", background: "rgba(30,40,70,0.9)", color: "#F0EFEC", font: "inherit", fontSize: "12px", fontWeight: "600" }}>Retour au globe</button>
      <div style={{ position: "absolute", right: "18px", top: "60px", zIndex: "4", display: "flex", flexDirection: "column", gap: "5px", alignItems: "flex-end", fontSize: "11px", color: "#97958D" }}><span>Intérêt Google par pays</span><span style={{ display: "flex", alignItems: "center", gap: "7px" }}>0<span aria-hidden="true" style={{ width: "90px", height: "7px", borderRadius: "999px", background: v.sel.verdict === 'Buzz' ? "linear-gradient(90deg, rgba(217,119,87,0.14), rgba(217,119,87,0.9))" : "linear-gradient(90deg, rgba(134,182,239,0.14), rgba(134,182,239,0.9))" }}></span>100</span></div>
      {v.pays ? (<div aria-hidden="true" style={{ position: "absolute", zIndex: "6", left: `${v.pays.x}px`, top: `${v.pays.y}px`, pointerEvents: "none", padding: "7px 11px", borderRadius: "8px", background: "rgba(27,36,64,0.96)", border: "1px solid rgba(225,224,217,0.14)", fontSize: "12px", whiteSpace: "nowrap" }}><span style={{ fontWeight: "600" }}>{v.pays.nom}</span> <span style={{ color: "#C3C2B7" }}>{v.pays.interet != null ? v.pays.interet + ' / 100' : 'pas assez de recherches'}</span></div>) : null}
      </>) : null}
      {v.hasSel ? null : (<div role="group" aria-label="Zoom" style={{ position: "absolute", right: "16px", bottom: "16px", zIndex: "4", display: "flex", flexDirection: "column", borderRadius: "12px", border: "1px solid rgba(225,224,217,0.12)", background: "rgba(30,40,70,0.85)", overflow: "hidden" }}>
      <button className="tr-btn tr-ghost" onClick={v.zoomIn} aria-label="Zoomer" style={{ width: "40px", height: "40px", border: "none", background: "transparent", color: "#F0EFEC", display: "flex", alignItems: "center", justifyContent: "center" }}><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M12 5v14M5 12h14"></path></svg></button>
      <button className="tr-btn tr-ghost" onClick={v.zoomOut} aria-label="Dézoomer" style={{ width: "40px", height: "40px", border: "none", borderTop: "1px solid rgba(225,224,217,0.08)", background: "transparent", color: "#F0EFEC", display: "flex", alignItems: "center", justifyContent: "center" }}><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M5 12h14"></path></svg></button>
      <button className="tr-btn tr-ghost" onClick={v.zoomReset} aria-label="Vue globale" style={{ width: "40px", height: "40px", border: "none", borderTop: "1px solid rgba(225,224,217,0.08)", background: "transparent", color: "#F0EFEC", display: "flex", alignItems: "center", justifyContent: "center" }}><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true"><circle cx="12" cy="12" r="3"></circle><path d="M12 2v4M12 18v4M2 12h4M18 12h4"></path></svg></button>
      </div>)}

      {v.filterOpen ? (<>
      <section aria-label="Filtres" style={{ position: "absolute", left: "50%", bottom: "76px", transform: "translateX(-50%)", zIndex: "8", width: "380px", maxWidth: "calc(100% - 32px)", boxSizing: "border-box", padding: "18px", borderRadius: "18px", border: "1px solid rgba(225,224,217,0.12)", background: "#202B4C", boxShadow: "0 30px 80px rgba(0,0,0,0.55)", animation: "trRise .22s ease-out", display: "flex", flexDirection: "column", gap: "18px" }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
      <span style={{ fontFamily: "Sora, Inter, sans-serif", fontSize: "16px", fontWeight: "600" }}>Filtres</span>
      <button className="tr-btn" onClick={v.resetFilters} style={{ border: "none", background: "transparent", color: "#F09978", font: "inherit", fontSize: "13px", padding: "6px 8px", borderRadius: "8px" }}>Réinitialiser</button>
      </div>
      <div role="radiogroup" aria-label="Catégorie" style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
      <span className="tr-kicker">Catégorie</span>
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "8px" }}>
      <button className="tr-btn tr-card" role="radio" aria-checked={v.dAl} onClick={v.setAl}><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 3c4 3 6 6 6 9a6 6 0 01-12 0c0-3 2-6 6-9z"></path></svg><span style={{ fontWeight: "500", color: "#F0EFEC" }}>Aliments</span><span style={{ fontSize: "12px", color: "#97958D" }}>{v.countAl} {v.countAl > 1 ? 'signaux' : 'signal'}</span></button>
      <button className="tr-btn tr-card" role="radio" aria-checked={v.dBo} onClick={v.setBo}><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M9 3h6M10 3v3h4V3M7 9h10l1 10a2 2 0 01-2 2H8a2 2 0 01-2-2L7 9z"></path></svg><span style={{ fontWeight: "500", color: "#F0EFEC" }}>Boissons</span><span style={{ fontSize: "12px", color: "#97958D" }}>{v.countBo} {v.countBo > 1 ? 'signaux' : 'signal'}</span></button>
      </div>
      <span style={{ fontSize: "12px", color: "#7B7974" }}>Cliquer à nouveau pour afficher les deux.</span>
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
      <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between" }}><span className="tr-kicker">Netteté du verdict</span><span style={{ fontFamily: "Sora, Inter, sans-serif", fontSize: "20px", fontWeight: "600" }}>{v.forceLabel}</span></div>
      <label style={{ display: "block" }}><span style={{ position: "absolute", width: "1px", height: "1px", overflow: "hidden", clip: "rect(0 0 0 0)" }}>Score minimal, en écart à 0</span>
      <input className="tr-range" type="range" min="0" max="1.5" step="0.1" value={v.minForce} onChange={v.onForce} style={{ background: `linear-gradient(90deg, #3987E5 0%, #86B6EF ${v.forcePct}%, rgba(225,224,217,0.12) ${v.forcePct}%)` }} /></label>
      <div style={{ display: "flex", justifyContent: "space-between", fontSize: "11px", color: "#7B7974" }}><span>0</span><span>0,75</span><span>1,5</span></div>
      <span style={{ fontSize: "12px", color: "#97958D" }}>{v.forceHint}</span>
      </div>
      </section>
      </>) : null}

      <nav aria-label="Affichage" style={{ position: "absolute", left: "50%", bottom: "16px", transform: "translateX(-50%)", zIndex: "6", display: "flex", alignItems: "center", gap: "4px", padding: "5px", borderRadius: "999px", border: "1px solid rgba(225,224,217,0.12)", background: "rgba(30,40,70,0.88)", backdropFilter: "blur(14px)", boxShadow: "0 16px 40px rgba(0,0,0,0.45)" }}>
      <button className="tr-btn tr-pill tr-pill-t" aria-pressed={v.showT} onClick={v.toggleT}><span style={{ width: "8px", height: "8px", borderRadius: "50%", background: "#86B6EF", boxShadow: "0 0 10px #86B6EF" }}></span>Tendances<span className="tr-cnt">{v.countT}</span></button>
      <button className="tr-btn tr-pill tr-pill-b" aria-pressed={v.showB} onClick={v.toggleB}><span style={{ width: "7px", height: "7px", background: "#D97757", transform: "rotate(45deg)", boxShadow: "0 0 10px #D97757" }}></span>Buzz<span className="tr-cnt">{v.countB}</span></button>
      <span aria-hidden="true" style={{ width: "1px", height: "20px", background: "rgba(225,224,217,0.14)", margin: "0 4px" }}></span>
      <button className="tr-btn tr-pill" aria-expanded={v.filterOpen} onClick={v.toggleFilters} style={{ color: "#E1E0D9" }}><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true"><path d="M4 7h10M18 7h2M4 17h4M12 17h8"></path><circle cx="16" cy="7" r="2"></circle><circle cx="10" cy="17" r="2"></circle></svg>Filtres
      {v.hasActive ? (<><span style={{ minWidth: "20px", height: "20px", padding: "0 6px", boxSizing: "border-box", borderRadius: "10px", background: "#86B6EF", color: "#19213B", fontSize: "11px", fontWeight: "700", display: "flex", alignItems: "center", justifyContent: "center" }}>{v.activeCount}</span></>) : null}
      </button>
      </nav>

      <button className="tr-btn tr-orb" onClick={v.toggleChat} aria-pressed={v.chatOpen} aria-label="Afficher ou replier ASTRA" style={{ position: "absolute", left: "14px", bottom: "8px", zIndex: "6", display: "flex", flexDirection: "column", alignItems: "center", gap: "0", borderRadius: "16px", padding: "0 4px 6px" }}>
      <canvas ref={v.setOrb} aria-hidden="true" style={{ width: "92px", height: "92px", display: "block" }}></canvas>
      <span style={{ marginTop: "-10px", fontFamily: "Sora, Inter, sans-serif", fontSize: "12px", fontWeight: "700", letterSpacing: "2px", color: v.astraColor }}>ASTRA</span>
      </button>
      </div>

      <div style={{ display: "flex", justifyContent: "space-between", fontSize: "12px", color: "#7B7974" }}>
      <span><span style={{ color: "#E1E0D9", fontWeight: "600" }}>{v.shownCount}</span> signaux affichés · données réelles{v.releve ? ', veille du ' + v.releve : ''} · {v.astraMode}</span>
      <span>{v.hasSel ? 'Survoler un pays pour voir son intérêt' : 'Glisser pour tourner · cliquer un point pour ouvrir'}</span>
      </div>
      </main>

      {v.hasSel ? (<>
      <aside key={v.sel.name} aria-label="Détail du signal" className="tr-scroll" style={{ animation: "trSlideR .3s cubic-bezier(.2,.8,.2,1)", width: "392px", flex: "none", height: "100%", boxSizing: "border-box", overflowY: "auto", overscrollBehavior: "contain", borderLeft: "1px solid rgba(225,224,217,0.08)" }}>
      <div>
      <div style={{ padding: "24px 24px 20px", display: "flex", flexDirection: "column", gap: "16px", borderBottom: "1px solid rgba(225,224,217,0.08)" }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "10px" }}>
      <span className="tr-kicker">{v.sel.region} · {v.sel.country}</span>
      <span style={{ display: "flex", gap: "8px" }}>
      <button className="tr-btn tr-ghost" onClick={v.sel.toggleFollow} aria-pressed={v.sel.followed} aria-label={v.sel.followLabel} style={{ width: "36px", height: "36px", borderRadius: "50%", border: "1px solid rgba(225,224,217,0.14)", background: "transparent", color: v.sel.followColor, display: "flex", alignItems: "center", justifyContent: "center" }}><svg width="15" height="15" viewBox="0 0 24 24" fill={v.sel.followFill} stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M6 4h12v17l-6-4-6 4z"></path></svg></button>
      <button className="tr-btn tr-ghost" onClick={v.closeSel} aria-label="Fermer le détail" style={{ width: "36px", height: "36px", borderRadius: "50%", border: "1px solid rgba(225,224,217,0.14)", background: "transparent", color: "#F0EFEC", display: "flex", alignItems: "center", justifyContent: "center" }}><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"></path></svg></button>
      </span>
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
      <h2 style={{ margin: "0", fontFamily: "Sora, Inter, sans-serif", fontSize: "34px", fontWeight: "600", letterSpacing: "-0.8px", lineHeight: "1.08", textWrap: "balance" }}>{v.sel.name}</h2>
      <span style={{ fontSize: "13px", color: "#97958D" }}>{v.sel.fam}</span>
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
      <span style={{ fontFamily: "Sora, Inter, sans-serif", fontSize: "40px", fontWeight: "600", letterSpacing: "-1.4px", lineHeight: "1", color: v.sel.color }}>{v.sel.verdict}</span>
      <span style={{ fontSize: "14px", lineHeight: "1.5", color: "#E1E0D9" }}>{v.sel.phrase}</span>
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
      <div aria-hidden="true" style={{ position: "relative", height: "4px", borderRadius: "999px", background: "linear-gradient(90deg, #86B6EF, rgba(225,224,217,0.16) 50%, #D97757)" }}><span style={{ position: "absolute", left: `${v.sel.curseur}%`, top: "50%", width: "14px", height: "14px", transform: "translate(-50%,-50%)", borderRadius: "50%", background: v.sel.color, border: "3px solid #19213B", boxSizing: "border-box", boxShadow: "0 0 0 1.5px " + v.sel.color }}></span></div>
      <div style={{ display: "flex", justifyContent: "space-between", fontSize: "11px", color: "#97958D" }}><span>Va durer</span><span>Va retomber</span></div>
      </div>
      <span style={{ fontSize: "13px", color: "#97958D", textWrap: "balance" }}>A décollé en {v.sel.t0}. Verdict vérifiable en {v.sel.vv}.</span>
      </div>
      <div className="tr-fiche" style={{ padding: "0 24px 20px" }}>
      {v.sel.avertissements.map((a) => (<span key={a} style={{ display: "block", paddingTop: "14px", fontSize: "12px", color: "#F09978" }}>À noter : {a}</span>))}
      <Fiche d={v.sel.d} couleur={v.sel.color} />
      </div>
      </div>
      <div style={{ position: "sticky", bottom: "0", zIndex: "2", display: "flex", gap: "10px", padding: "16px 24px 20px", borderTop: "1px solid rgba(225,224,217,0.08)", background: "#19213B" }}>
      <button className="tr-btn tr-lime" onClick={v.openBrief} style={{ flex: "1.4", height: "46px", borderRadius: "10px", font: "inherit", fontWeight: "600", display: "flex", alignItems: "center", justifyContent: "center", gap: "8px" }}><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 3l1.8 4.7L18.5 9.5l-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8z"></path><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"></path></svg>Générer un brief</button>
      <button className="tr-btn tr-out" onClick={v.sel.toggleFollow} aria-pressed={v.sel.followed} style={{ flex: "1", height: "46px", borderRadius: "10px", font: "inherit", fontWeight: "500", display: "flex", alignItems: "center", justifyContent: "center", gap: "8px" }}><svg width="15" height="15" viewBox="0 0 24 24" fill={v.sel.followFill} stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M6 4h12v17l-6-4-6 4z"></path></svg>{v.sel.followLabel}</button>
      </div>
      </aside>
      </>) : null}
      </div>

      {v.menuOpen ? (<>
      <div style={{ position: "absolute", inset: "0", zIndex: "18" }}>
      <div onClick={v.toggleMenu} style={{ position: "absolute", inset: "0", background: "rgba(0,0,0,0.45)", animation: "trFade .2s ease-out" }}></div>
      <aside aria-label="Menu" style={{ position: "absolute", top: "0", left: "0", bottom: "0", zIndex: "19", width: "340px", maxWidth: "88%", boxSizing: "border-box", display: "flex", flexDirection: "column", background: "#1E2846", borderRight: "1px solid rgba(225,224,217,0.1)", animation: "trSlideL .25s ease-out", boxShadow: "24px 0 60px rgba(0,0,0,0.5)" }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", padding: "18px 18px 14px 24px" }}>
      <span style={{ fontFamily: "Sora, Inter, sans-serif", fontWeight: "700", fontSize: "16px", letterSpacing: "0.6px" }}>FOREC<span style={{ color: "#F09978" }}>ASTRO</span></span>
      <button className="tr-btn tr-ghost" onClick={v.toggleMenu} aria-label="Fermer le menu" style={{ width: "40px", height: "40px", borderRadius: "50%", border: "none", background: "transparent", color: "#97958D", display: "flex", alignItems: "center", justifyContent: "center" }}><svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"></path></svg></button>
      </div>
      <nav style={{ padding: "0 12px" }}><div style={{ display: "flex", alignItems: "center", gap: "12px", padding: "12px 14px", borderRadius: "10px", background: "rgba(134,182,239,0.1)", color: "#CDE2FB", fontWeight: "500" }}><svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M6 4h12v17l-6-4-6 4z"></path></svg>Signaux suivis<span style={{ marginLeft: "auto", fontSize: "12px", color: "#97958D" }}>{v.followCount}</span></div></nav>
      <div className="tr-scroll" style={{ flex: "1", overflowY: "auto", padding: "10px 12px 20px", display: "flex", flexDirection: "column", gap: "4px" }}>
      {v.noFollow ? (<><div style={{ margin: "12px", padding: "18px", borderRadius: "12px", border: "1px dashed rgba(225,224,217,0.18)", color: "#97958D", lineHeight: "1.6", fontSize: "13px" }}>Aucun signal suivi pour l'instant. Ouvrez un signal et cliquez sur « Suivre » : sa veille sera alors prévue le lundi et le jeudi.</div></>) : null}
      {(v.followList || []).map((f, $index) => (<React.Fragment key={$index}>
      <button className="tr-btn tr-res" onClick={f.pick} style={{ width: "100%", textAlign: "left", display: "flex", alignItems: "center", gap: "12px", padding: "12px 14px", borderRadius: "10px", border: "none", background: "transparent", color: "#F0EFEC", font: "inherit" }}>
      <span style={{ width: "9px", height: "9px", flex: "none", borderRadius: f.dotRadius, transform: f.dotRotate, background: f.color }}></span>
      <span style={{ display: "flex", flexDirection: "column", gap: "2px", minWidth: "0", flex: "1" }}><span style={{ fontWeight: "500", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{f.name}</span><span style={{ fontSize: "12px", color: "#97958D" }}>{f.verdict} · {f.country}</span></span>
      {f.watched ? (<><span style={{ flex: "none", display: "flex", alignItems: "center", gap: "6px", fontSize: "11px", padding: "4px 9px", borderRadius: "999px", background: "rgba(134,182,239,0.12)", color: "#86B6EF" }}><span style={{ width: "6px", height: "6px", borderRadius: "50%", background: "#86B6EF", animation: "trPulse 1.6s infinite" }}></span>Veille</span></>) : null}
      </button>
      </React.Fragment>))}
      </div>
      </aside>
      </div>
      </>) : null}

      {v.hasToast ? (<>
      <div role="status" style={{ position: "absolute", left: "50%", bottom: "96px", transform: "translateX(-50%)", zIndex: "25", display: "flex", alignItems: "center", gap: "10px", padding: "12px 18px", borderRadius: "12px", background: "#F0EFEC", color: "#19213B", fontSize: "13px", fontWeight: "600", animation: "trRise .25s ease-out", boxShadow: "0 16px 40px rgba(0,0,0,0.45)" }}>{v.toast}</div>
      </>) : null}

      {v.briefOpen ? (<>
      <div style={{ position: "absolute", inset: "0", zIndex: "30", background: "rgba(10,14,28,0.7)", backdropFilter: "blur(4px)", display: "flex", alignItems: "center", justifyContent: "center", padding: "24px", animation: "trFade .2s ease-out" }}>
      <section role="dialog" aria-label="Brief métier" className="tr-scroll" style={{ width: "640px", maxWidth: "100%", maxHeight: "calc(100% - 48px)", overflowY: "auto", boxSizing: "border-box", borderRadius: "20px", border: "1px solid rgba(225,224,217,0.14)", background: "#222E50", boxShadow: "0 40px 100px rgba(0,0,0,0.6)" }}>
      <div style={{ position: "sticky", top: "0", zIndex: "1", padding: "22px 24px 16px", background: "#222E50", borderBottom: "1px solid rgba(225,224,217,0.08)", display: "flex", flexDirection: "column", gap: "16px" }}>
      <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: "16px" }}>
      <div style={{ display: "flex", flexDirection: "column", gap: "6px" }}><span className="tr-kicker">{v.sel.name}</span><h2 style={{ margin: "0", fontFamily: "Sora, Inter, sans-serif", fontSize: "26px", fontWeight: "600", letterSpacing: "-0.6px" }}>{v.briefTitle}</h2></div>
      <button className="tr-btn tr-ghost" onClick={v.closeBrief} aria-label="Fermer le brief" style={{ width: "38px", height: "38px", borderRadius: "50%", border: "none", background: "transparent", color: "#97958D", display: "flex", alignItems: "center", justifyContent: "center" }}><svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"></path></svg></button>
      </div>
      {v.briefPick ? (<><p style={{ margin: "0", color: "#97958D", fontSize: "14px" }}>Pour quel public ? Le brief reprend seulement les données réelles.</p></>) : null}
      {v.briefPickNot ? (<><div role="tablist" style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>{(v.auds || []).map((a, $index) => (<React.Fragment key={$index}><button className="tr-btn tr-tab" role="tab" aria-selected={a.on} onClick={a.pick}>{a.label}</button></React.Fragment>))}</div></>) : null}
      </div>
      <div style={{ padding: "20px 24px 24px" }}>
      {v.briefPick ? (<><div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(180px, 1fr))", gap: "10px" }}>{(v.auds || []).map((a, $index) => (<React.Fragment key={$index}><button className="tr-btn tr-card" onClick={a.pick} style={{ minHeight: "84px" }}><span style={{ fontWeight: "600", fontSize: "14px", color: "#F0EFEC" }}>{a.label}</span><span style={{ fontSize: "12px", color: "#97958D" }}>{a.desc}</span></button></React.Fragment>))}</div></>) : null}
      {v.briefLoading ? (<><div style={{ display: "flex", flexDirection: "column", gap: "12px" }}><div style={{ display: "flex", alignItems: "center", gap: "10px", color: "#F09978", fontSize: "13px" }}><span style={{ width: "8px", height: "8px", borderRadius: "50%", background: "#F09978", animation: "trPulse 1s infinite" }}></span>Assemblage du brief…</div><div className="tr-sk" style={{ width: "40%" }}></div><div className="tr-sk" style={{ width: "92%" }}></div><div className="tr-sk" style={{ width: "78%" }}></div><div className="tr-sk" style={{ width: "35%", marginTop: "10px" }}></div><div className="tr-sk" style={{ width: "86%" }}></div></div></>) : null}
      {v.briefReady ? (<>
      <div style={{ display: "flex", flexDirection: "column", gap: "4px", animation: "trFade .25s ease-out" }}>
      {(v.briefSections || []).map((b, $index) => (<React.Fragment key={$index}>
      <div style={{ display: "flex", gap: "16px", padding: "14px 0", borderBottom: "1px solid rgba(225,224,217,0.08)" }}><span className="tr-num">{b.num}</span><div style={{ flex: "1", display: "flex", flexDirection: "column", gap: "8px" }}><span style={{ fontWeight: "600" }}>{b.h}</span>
      {(b.items || []).map((it, $index) => (<React.Fragment key={$index}><div style={{ display: "flex", gap: "10px", fontSize: "13px", lineHeight: "1.55", color: "#C3C2B7" }}><span style={{ flex: "none", width: "5px", height: "5px", marginTop: "8px", borderRadius: "50%", background: "#F09978" }}></span><span>{it.t}</span></div></React.Fragment>))}
      </div></div>
      </React.Fragment>))}
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "12px", paddingTop: "16px" }}><span style={{ fontSize: "12px", color: "#7B7974" }}>Assemblé à partir des données réelles, sans LLM</span><button className="tr-btn tr-lime" onClick={v.copyBrief} style={{ height: "40px", padding: "0 16px", borderRadius: "10px", font: "inherit", fontWeight: "600" }}>Copier le brief</button></div>
      </div>
      </>) : null}
      </div>
      </section>
      </div>
      </>) : null}
      </div>
    );
  }
}
