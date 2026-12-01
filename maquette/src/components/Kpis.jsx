import React from 'react';
import { nomPays } from '../data/signals.js';
import { nb, dec, pc, signe, fmtJour, datesFr } from '../lib/format.js';

// Les KPI de la veille, lus tels quels dans le JSON. Un champ absent n'est pas affiché :
// sa raison est dans « Données non disponibles ».
const T = { titre: { fontWeight: '600' }, gris: { fontSize: '12px', color: '#97958D', lineHeight: '1.5' }, corps: { fontSize: '13px', lineHeight: '1.5', color: '#C3C2B7' } };

function Section({ num, titre, droite, dernier, children }) {
  return (
    <div style={{ display: 'flex', gap: '16px', padding: '18px 0', borderBottom: dernier ? 'none' : '1px solid rgba(225,224,217,0.08)' }}>
      <span className="tr-num">{num}</span>
      <div style={{ flex: '1', minWidth: '0', display: 'flex', flexDirection: 'column', gap: '12px' }}>
        <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', gap: '10px' }}><span style={T.titre}>{titre}</span>{droite ? <span style={{ fontSize: '11px', color: '#97958D', textAlign: 'right' }}>{droite}</span> : null}</div>
        {children}
      </div>
    </div>
  );
}

function Barre({ nom, x, max, couleur, fmt }) {
  return (
    <div style={{ display: 'grid', gridTemplateColumns: '76px 1fr auto', alignItems: 'center', gap: '10px', fontSize: '12px', color: '#97958D' }}>
      <span>{nom}</span>
      <span style={{ height: '6px', borderRadius: '999px', background: 'rgba(225,224,217,0.08)', overflow: 'hidden' }}><span style={{ display: 'block', height: '100%', width: (max ? Math.max(1, 100 * x / max) : 0) + '%', background: couleur, borderRadius: '999px' }}></span></span>
      <span style={{ minWidth: '56px', textAlign: 'right', color: '#C3C2B7', fontVariantNumeric: 'tabular-nums' }}>{fmt(x)}</span>
    </div>
  );
}

// variation : relative (0,125 = +12,5 %) ; points : déjà sur 100
function Kpi({ nom, v, avant, fmt, variation, points, couleur }) {
  if (v == null) return null;
  const ecart = variation != null ? signe(100 * variation) + ' %' : points != null ? signe(points) + ' pts' : null;
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
      <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', gap: '12px' }}>
        <span style={T.corps}>{nom}</span>
        <span style={{ flex: 'none', fontFamily: 'Sora, Inter, sans-serif', fontSize: '17px', fontWeight: '600', fontVariantNumeric: 'tabular-nums' }}>{fmt(v)}{ecart ? <span style={{ marginLeft: '8px', fontFamily: 'Inter, sans-serif', fontSize: '12px', fontWeight: '500', color: '#97958D' }}>{ecart}</span> : null}</span>
      </div>
      {avant != null ? (<><Barre nom="Maintenant" x={v} max={Math.max(v, avant)} couleur={couleur} fmt={fmt} /><Barre nom="Avant" x={avant} max={Math.max(v, avant)} couleur="rgba(225,224,217,0.35)" fmt={fmt} /></>) : null}
    </div>
  );
}

function Lecture({ b }) {
  return (<>
    {b.comparaison ? <span style={T.gris}>Comparaison : {datesFr(b.comparaison)}.</span> : null}
    {b.attention ? <span style={T.gris}><span style={{ color: '#F09978', fontWeight: '600' }}>Attention</span> : {b.attention}</span> : null}
  </>);
}

const n2 = (b, quoi) => nb(b.n) + ' ' + quoi + (b.n_precedent != null ? ' (avant : ' + nb(b.n_precedent) + ')' : '');

export default function Kpis({ d, couleur, premier }) {
  const v = d.veille, blocs = [];
  if (!v) return <Section num={String(premier).padStart(2, '0')} titre="Veille" dernier><span style={T.corps}>Pas encore lancée pour ce sujet.</span></Section>;
  const k = v.kpis, g = k.google_trends, t = k.tiktok, ig = k.instagram, y = k.youtube, c = k.youtube_commentaires, x = k.x;
  const aj = (titre, droite, corps) => blocs.push({ titre, droite, corps });
  if (g && (g.interet_moyen_3j != null || g.regions)) aj('Recherches Google', null, <>
    <Kpi nom="Intérêt sur 3 jours, sur 100" v={g.interet_moyen_3j} avant={g.valeur_avant} fmt={dec} variation={g.variation_3j} couleur={couleur} />
    <Lecture b={g} />
    {g.regions ? <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
      <span style={T.corps}>Pays où l’on cherche le plus ce sujet</span>
      {g.regions.slice(0, 6).map((r) => (
        <div key={r.iso} style={{ display: 'grid', gridTemplateColumns: '118px 1fr auto', alignItems: 'center', gap: '10px', fontSize: '12px', color: '#C3C2B7' }}>
          <span>{nomPays(r.iso, r.region)}</span>
          <span style={{ height: '6px', borderRadius: '999px', background: 'rgba(225,224,217,0.08)', overflow: 'hidden' }}><span style={{ display: 'block', height: '100%', width: r.interet + '%', background: couleur, borderRadius: '999px' }}></span></span>
          <span style={{ minWidth: '28px', textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>{r.interet}</span>
        </div>))}
      <span style={T.gris}>100 = le pays où ce sujet pèse le plus dans les recherches. Ce n’est pas un nombre de recherches.</span>
    </div> : null}
  </>);
  if (t) aj('TikTok', n2(t, 'vidéos'), <>
    <Kpi nom="Vues des vidéos des 7 derniers jours" v={t.vues_nouvelles_videos_7j} avant={t.valeur_avant} fmt={nb} variation={t.variation} couleur={couleur} />
    {t.concentration ? <Kpi nom="Part de la vidéo la plus vue" v={t.concentration.part_vues_top_video} avant={t.concentration.valeur_avant} fmt={pc} points={t.concentration.variation_pts} couleur={couleur} /> : null}
    {t.enregistrements ? <Kpi nom="Enregistrements par vue" v={t.enregistrements.taux_enregistrement} avant={t.enregistrements.valeur_avant} fmt={pc} points={t.enregistrements.variation_pts} couleur={couleur} /> : null}
    {t.plafond_atteint ? <span style={T.gris}>Limite de collecte atteinte : il y avait sans doute plus de vidéos.</span> : null}
    <Lecture b={t} />
  </>);
  if (ig) aj('Instagram', nb(ig.n) + ' Reels lus', <><Kpi nom="Reels populaires publiés depuis 90 jours" v={ig.reels_populaires_90j} avant={ig.valeur_avant} fmt={nb} variation={ig.variation} couleur={couleur} /><Kpi nom="Soit, parmi les Reels lus" v={ig.part_reels_recents_90j} fmt={pc} couleur={couleur} /><Lecture b={ig} /></>);
  if (y) aj('YouTube', n2(y, 'vidéos'), <><Kpi nom="Engagement : j’aime et commentaires par vue" v={y.taux_engagement_6m} avant={y.valeur_avant} fmt={pc} points={y.variation_pts} couleur={couleur} /><Lecture b={y} /></>);
  if (c) aj('Commentaires YouTube', n2(c, 'classés'), <>
    <Kpi nom="Positifs" v={c.part_positifs_6m} avant={c.valeur_avant_positifs} fmt={pc} points={c.variation_pts_positifs} couleur={couleur} />
    <Kpi nom="Négatifs" v={c.part_negatifs_6m} avant={c.valeur_avant_negatifs} fmt={pc} points={c.variation_pts_negatifs} couleur={couleur} />
    <Kpi nom="Envie d’essayer, d’acheter ou de refaire" v={c.part_intention_6m} avant={c.valeur_avant_intention} fmt={pc} points={c.variation_pts_intention} couleur={couleur} />
    <Lecture b={c} />
  </>);
  if (x) aj('X (Twitter)', n2(x, 'tweets'), <><Kpi nom="Tweets donnant un avis personnel" v={x.part_avis} avant={x.valeur_avant} fmt={pc} points={x.variation_pts} couleur={couleur} /><Lecture b={x} /></>);
  if (v.top_videos && v.top_videos.length) aj('Vidéos les plus vues', null, <div style={{ display: 'flex', flexDirection: 'column' }}>
    {v.top_videos.slice(0, 6).map((o) => {
      const nom = { tiktok: 'TikTok', instagram: 'Instagram', youtube: 'YouTube' }[o.plateforme] || o.plateforme;
      return <a key={o.url} href={/^https:\/\//.test(o.url) ? o.url : undefined} target="_blank" rel="noopener noreferrer" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '10px', fontSize: '13px', color: '#E1E0D9', textDecoration: 'none', padding: '6px 0' }}><span>{nom}, {fmtJour(o.publiee_le)}</span><span style={{ display: 'flex', alignItems: 'center', gap: '8px', color: '#C3C2B7', fontVariantNumeric: 'tabular-nums' }}>{nb(o.vues)} vues<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="#97958D" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M7 17L17 7M9 7h8v8"></path></svg></span></a>;
    })}
  </div>);
  if (d.manquants && d.manquants.length) aj('Données non disponibles', null, <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>{d.manquants.map((m) => <span key={m.champ} style={T.gris}><span style={{ color: '#C3C2B7' }}>{m.champ}</span> : {m.raison}</span>)}</div>);
  return blocs.map((b, i) => <Section key={b.titre} num={String(premier + i).padStart(2, '0')} titre={b.titre} droite={b.droite} dernier={i === blocs.length - 1}>{b.corps}</Section>);
}
