import React from 'react';
import { nomPays } from '../data/signals.js';
import { nb, pc, signe, fmtJour } from '../lib/format.js';
import Kpis from './Kpis.jsx';

// Fiche simple d'un signal : l'essentiel d'abord, tous les chiffres dans le bloc replié.
// Rien n'est inventé : une donnée absente du JSON n'est pas affichée.
const titre = { margin: '0', fontFamily: 'Sora, Inter, sans-serif', fontSize: '16px', fontWeight: '600', letterSpacing: '-0.2px' };
const petit = { fontSize: '12px', lineHeight: '1.5', color: '#97958D' };

const Bloc = ({ t, children }) => <section style={{ padding: '22px 0', borderTop: '1px solid rgba(225,224,217,0.08)', display: 'flex', flexDirection: 'column', gap: '14px' }}><h3 style={titre}>{t}</h3>{children}</section>;

// Sens d'une évolution : moins de 5 % = stable (choix d'affichage)
const sens = (x) => (Math.abs(x) < 0.05 ? 'stable' : x > 0 ? 'en hausse' : 'en baisse');

function Ou({ regions, couleur }) {
  return <div style={{ display: 'flex', flexDirection: 'column', gap: '9px' }}>
    {regions.slice(0, 3).map((r) => (
      <div key={r.iso} style={{ display: 'grid', gridTemplateColumns: '120px 1fr', alignItems: 'center', gap: '12px', fontSize: '14px' }}>
        <span>{nomPays(r.iso, r.region)}</span>
        <span style={{ height: '8px', borderRadius: '999px', background: 'rgba(225,224,217,0.08)', overflow: 'hidden' }}><span style={{ display: 'block', height: '100%', width: r.interet + '%', background: couleur, borderRadius: '999px' }}></span></span>
      </div>))}
  </div>;
}

function Avis({ c }) {
  const pos = c.part_positifs_6m, neg = c.part_negatifs_6m, neutre = Math.max(0, 1 - pos - neg);
  const parts = [['Aiment', pos, '#86B6EF'], ['Neutres', neutre, 'rgba(225,224,217,0.22)'], ['N’aiment pas', neg, '#D97757']];
  return <>
    <div role="img" aria-label={parts.map(([n, v]) => n + ' ' + pc(v)).join(', ')} style={{ display: 'flex', gap: '2px', height: '12px' }}>
      {parts.map(([n, v, col], i) => v > 0 ? <span key={n} style={{ flex: v + ' 0 0', minWidth: '3px', background: col, borderRadius: i === 0 ? '6px 2px 2px 6px' : i === 2 ? '2px 6px 6px 2px' : '2px' }}></span> : null)}
    </div>
    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, auto)', justifyContent: 'space-between' }}>
      {parts.map(([n, v, col]) => <span key={n} style={{ display: 'flex', flexDirection: 'column', gap: '2px' }}><span style={{ fontSize: '17px', fontWeight: '600', fontVariantNumeric: 'tabular-nums' }}>{Math.round(100 * v)} %</span><span style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '12px', color: '#97958D' }}><span style={{ width: '8px', height: '8px', borderRadius: '2px', background: col }}></span>{n}</span></span>)}
    </div>
    {c.part_intention_6m != null ? <p style={{ margin: '0', fontSize: '14px', lineHeight: '1.5', color: '#E1E0D9' }}><strong style={{ fontWeight: '600' }}>{Math.round(100 * c.part_intention_6m)} %</strong> veulent l’essayer, l’acheter ou le refaire.</p> : null}
    <span style={petit}>Sur {nb(c.n)} commentaires YouTube des 6 derniers mois : un ordre de grandeur.</span>
  </>;
}

function Videos({ videos }) {
  return <div style={{ display: 'flex', flexDirection: 'column' }}>{videos.slice(0, 3).map((o, i) => (
    <a key={o.url} className="tr-res" href={/^https:\/\//.test(o.url) ? o.url : undefined} target="_blank" rel="noopener noreferrer" style={{ display: 'grid', gridTemplateColumns: '1fr auto', alignItems: 'center', gap: '12px', margin: '0 -10px', padding: '10px', borderRadius: '10px', color: '#F0EFEC', textDecoration: 'none' }}>
      <span style={{ display: 'flex', flexDirection: 'column', gap: '2px' }}><span style={{ fontSize: '14px', fontWeight: '500' }}>{vuesCourtes(o.vues)} de vues</span><span style={{ fontSize: '12px', color: '#97958D' }}>{({ tiktok: 'TikTok', instagram: 'Instagram', youtube: 'YouTube' })[o.plateforme] || o.plateforme}, {fmtJour(o.publiee_le)}</span></span>
      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#97958D" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M7 17L17 7M9 7h8v8"></path></svg>
    </a>))}</div>;
}
const vuesCourtes = (x) => (x >= 1e6 ? (x / 1e6).toLocaleString('fr-FR', { maximumFractionDigits: 1 }) + (x >= 2e6 ? ' millions' : ' million') : nb(x));

// « 576 589 vues » : une phrase par source, sans jargon
function moment(k) {
  const out = [], g = k.google_trends || {}, t = k.tiktok, i = k.instagram;
  if (g.variation_3j != null) out.push(['Recherches Google', sens(g.variation_3j), signe(100 * g.variation_3j, 0) + ' % en 3 jours']);
  if (t) out.push(['Vues TikTok', vuesCourtes(t.vues_nouvelles_videos_7j), nb(t.n) + ' vidéos trouvées en 7 jours']);
  if (i) out.push(['Reels populaires', nb(i.reels_populaires_90j) + ' récents', 'contre ' + nb(i.n_precedent) + ' les 3 mois d’avant']);
  return out;
}

export default function Fiche({ d, couleur }) {
  const v = d.veille;
  if (!v) return <Bloc t="Veille"><span style={petit}>Pas encore lancée pour ce signal.</span></Bloc>;
  const k = v.kpis, g = k.google_trends || {}, c = k.youtube_commentaires, m = moment(k);
  return <>
    {g.regions && g.regions.length ? <Bloc t="Où on le cherche le plus"><Ou regions={g.regions} couleur={couleur} />{g.attention ? <span style={petit}>Recherches Google sur 12 mois.</span> : null}</Bloc> : null}
    {c ? <Bloc t="Ce que les gens en pensent"><Avis c={c} /></Bloc> : null}
    {m.length ? <Bloc t="En ce moment"><div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>{m.map(([n, val, p]) => (
      <div key={n} style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', gap: '12px' }}><span style={{ fontSize: '14px', color: '#C3C2B7' }}>{n}</span><span style={{ textAlign: 'right', display: 'flex', flexDirection: 'column', gap: '1px' }}><span style={{ fontSize: '15px', fontWeight: '600' }}>{val}</span><span style={{ fontSize: '12px', color: '#97958D' }}>{p}</span></span></div>))}</div></Bloc> : null}
    {v.top_videos && v.top_videos.length ? <Bloc t="Les vidéos qui marchent"><Videos videos={v.top_videos} /></Bloc> : null}
    <details className="tr-det" style={{ borderTop: '1px solid rgba(225,224,217,0.08)' }}>
      <summary style={{ padding: '18px 0', cursor: 'pointer', fontSize: '14px', color: '#C3C2B7' }}>Tous les chiffres et leurs limites</summary>
      <span style={{ ...petit, display: 'block' }}>Score du modèle : {d.prediction.score.toLocaleString('fr-FR')}. Négatif = tendance, positif = buzz. Ce n’est pas un pourcentage. Le verdict vient des recherches Google seules, la veille (relevée le {fmtJour(v.dernier_releve)}) ne le change pas.</span>
      <Kpis d={d} couleur={couleur} premier={1} />
    </details>
  </>;
}
