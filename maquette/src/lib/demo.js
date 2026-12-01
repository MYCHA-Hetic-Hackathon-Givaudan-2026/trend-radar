import { ROWS, nomPays } from '../data/signals.js';
import { fmtMois, fmtJour, fmtScore, nettete, nb, pc, dec, signe } from './format.js';

// ASTRA est une DÉMO : réponses par mots-clés, sans LLM. Les chiffres cités sont ceux des JSON.
const norm = (x) => x.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[’']/g, ' ');

function astraSearch(text) {
  const q = norm(text);
  const wantT = /tendance/.test(q), wantB = /buzz/.test(q);
  const verdict = wantT && !wantB ? 'T' : wantB && !wantT ? 'B' : null;
  const fam = /boisson|latte|cafe|drink/.test(q) ? 'Boisson' : /aliment|plat|dessert|gateau|cake|manger|food/.test(q) ? 'Aliment' : null;
  const iso = [...new Set(ROWS.map((r) => r.cc).filter(Boolean))].find((c) => q.includes(norm(nomPays(c))));
  const res = ROWS.filter((r) => (!verdict || r.v === verdict) && (!fam || r.fam === fam) && (!iso || r.cc === iso)).sort((a, b) => b.force - a.force);
  return { res, verdict, crit: [fam ? fam.toLowerCase() : null, iso ? nomPays(iso) : null].filter(Boolean).join(', '), any: !!(verdict || fam || iso) };
}

const AUDS = [
  { id: 'sales', label: 'Commerciaux', desc: 'Message et marchés' },
  { id: 'mgmt', label: 'Managers', desc: 'Verdict, preuves et réserves' },
  { id: 'supply', label: 'Supply', desc: 'Calendrier et marchés' },
  { id: 'lab', label: 'Laboratoires', desc: 'Ce que disent les consommateurs' },
  { id: 'crea', label: 'Équipes créatives', desc: 'Contenus qui marchent' }
];

// Briefs : uniquement des phrases construites à partir du JSON. Une donnée absente n'est pas citée.
function sections(r, aud) {
  const d = r.d, k = d.veille ? d.veille.kpis : {}, g = k.google_trends || {}, c = k.youtube_commentaires, t = k.tiktok, y = k.youtube, ig = k.instagram;
  const S = (h, items) => ({ h, items: items.filter(Boolean).map((x) => ({ t: x })) });
  const verdict = r.n + ' : ' + (r.v === 'T' ? 'tendance' : 'buzz') + ' selon le modèle (score ' + fmtScore(r.score) + ', ' + nettete(r) + ').';
  const sens = 'Un score négatif annonce une tendance, un score positif un buzz ; ce n’est pas un pourcentage.';
  const decollage = 'Décollage des recherches Google en ' + fmtMois(r.t0) + '.';
  const marches = (g.regions || []).slice(0, 5).map((p) => nomPays(p.iso, p.region) + ' : ' + p.interet + ' / 100');
  const avis = c ? [pc(c.part_positifs_6m) + ' de commentaires positifs, ' + pc(c.part_negatifs_6m) + ' de négatifs (' + nb(c.n) + ' commentaires YouTube classés, 6 derniers mois).', pc(c.part_intention_6m) + ' expriment l’envie d’essayer, d’acheter ou de refaire.'] : [];
  const interet = g.interet_moyen_3j != null ? 'Intérêt Google sur 3 jours : ' + dec(g.interet_moyen_3j) + (g.variation_3j != null ? ' (' + signe(100 * g.variation_3j) + ' % par rapport aux 3 jours d’avant)' : '') + '.' : null;
  const manque = d.manquants.map((m) => m.champ + ' : ' + m.raison);
  const limites = ['Verdict vérifiable en ' + fmtMois(r.t0, 24) + ' (24 mois après le décollage).', 'La veille informe, elle n’influence pas le verdict.', c ? 'Échantillons limités : ' + nb(c.n) + ' commentaires' + (t ? ', ' + nb(t.n) + ' vidéos TikTok' : '') + '.' : null];
  const videos = (d.veille ? d.veille.top_videos : []).slice(0, 4).map((o) => ({ tiktok: 'TikTok', instagram: 'Instagram', youtube: 'YouTube' }[o.plateforme] || o.plateforme) + ', ' + fmtJour(o.publiee_le) + ' : ' + nb(o.vues) + ' vues');
  if (aud === 'sales') return [S('Message clé', [verdict, decollage]), S('Marchés où l’on cherche le plus', marches), S('Ce que disent les consommateurs', avis), S('À savoir', limites)];
  if (aud === 'mgmt') return [S('Verdict du modèle', [verdict, sens, decollage]), S('Signaux de veille', [interet, y ? 'Engagement YouTube : ' + pc(y.taux_engagement_6m) + (y.valeur_avant != null ? ' (avant : ' + pc(y.valeur_avant) + ')' : '') + '.' : null, ig ? 'Reels populaires de moins de 90 jours : ' + nb(ig.reels_populaires_90j) + ' (avant : ' + nb(ig.n_precedent) + ').' : null, ...avis]), S('Réserves', limites), ...(manque.length ? [S('Données non disponibles', manque)] : [])];
  if (aud === 'supply') return [S('Calendrier', [decollage, 'Verdict : ' + (r.v === 'T' ? 'tendance' : 'buzz') + ', vérifiable en ' + fmtMois(r.t0, 24) + '.']), S('Marchés où l’on cherche le plus', marches), S('Non disponible', ['Matières premières et prix : pas de donnée réelle dans le projet à ce jour.'])];
  if (aud === 'lab') return [S('Ce que disent les consommateurs', avis), S('Intérêt pour refaire ou garder', [t && t.enregistrements ? 'Enregistrements TikTok : ' + pc(t.enregistrements.taux_enregistrement) + ' des vues (' + nb(t.n) + ' vidéos, 7 derniers jours).' : null]), S('Non disponible', ['Profil aromatique et ingrédients : pas de donnée réelle dans le projet à ce jour.'])];
  return [S('Contenus les plus vus', videos), S('Diffusion', [t && t.concentration ? 'La vidéo la plus vue prend ' + pc(t.concentration.part_vues_top_video) + ' des vues TikTok des 7 derniers jours.' : null, marches[0] ? 'Marché n° 1 : ' + marches[0] + '.' : null]), S('Verdict du modèle', [verdict])];
}
const briefOf = (r, aud) => sections(r, aud).filter((x) => x.items.length);
const COL_T = '#86B6EF', COL_B = '#D97757';

export { norm, astraSearch, AUDS, briefOf, COL_T, COL_B };
