// Les signaux affichés viennent des JSON réels de l'API Forecastro (GET /resultat/{mot_cle}),
// copiés dans ./sujets. Aucun chiffre n'est ajouté ici. Pour mettre à jour : remplacer les JSON.
import * as d3 from 'd3';
import * as topojson from 'topojson-client';
import world from 'world-atlas/countries-110m.json';
import ISO from './iso.json';
export { ISO };

const fichiers = import.meta.glob('./sujets/*.json', { eager: true, import: 'default' });

const nomsFr = new Intl.DisplayNames(['fr'], { type: 'region' });
export const nomPays = (iso, secours) => { try { return nomsFr.of(iso) || secours || iso; } catch { return secours || iso; } };

const REGIONS = {
  'Europe': 'AL AD AT BY BE BA BG HR CY CZ DK EE FI FR DE GR HU IS IE IT LV LI LT LU MT MD MC ME NL MK NO PL PT RO RU SM RS SK SI ES SE CH UA GB VA',
  'Amérique du Nord': 'US CA', 'Amérique latine': 'MX BR AR CL CO PE VE EC BO PY UY GT HN NI CR PA SV CU DO PR JM',
  'Océanie': 'AU NZ FJ PG PF', 'Moyen-Orient': 'AE SA QA KW BH OM YE JO LB IL TR IQ IR SY',
  'Asie': 'CN JP KR TW HK SG MY TH VN PH ID IN PK BD LK NP KZ', 'Afrique': 'ZA NG MA DZ TN EG KE GH GA CI SN CM ET'
};
export const regionDe = (iso) => Object.keys(REGIONS).find((k) => REGIONS[k].split(' ').includes(iso)) || 'Monde';

// Position du point : centre du plus grand morceau du pays où l'intérêt Google est maximal.
const pays = topojson.feature(world, world.objects.countries).features;
function centre(iso) {
  const f = pays.find((p) => p.id === ISO[iso]);
  if (!f) return null;
  const morceaux = f.geometry.type === 'MultiPolygon' ? f.geometry.coordinates.map((c) => ({ type: 'Polygon', coordinates: c })) : [f.geometry];
  return d3.geoCentroid(d3.greatest(morceaux, (g) => d3.geoArea(g)));
}

const majuscule = (s) => s[0].toUpperCase() + s.slice(1);

// n nom, v verdict (T tendance / B buzz), score du modèle, cc pays du point, d le JSON complet.
export const ROWS = Object.values(fichiers).map((d, i) => {
  const top = d.veille && d.veille.kpis.google_trends.region_top, c = top && centre(top.iso);
  return {
    i, d, n: majuscule(d.sujet), fam: d.categorie === 'beverage' ? 'Boisson' : 'Aliment',
    v: d.prediction.label === 'buzz' ? 'B' : 'T', score: d.prediction.score, force: Math.abs(d.prediction.score),
    t0: d.prediction.t0, dp: d.detecte_le, cc: top ? top.iso : null, pays: top ? nomPays(top.iso, top.region) : null,
    lon: c ? c[0] : null, lat: c ? c[1] : null
  };
});

export const DERNIER_RELEVE = ROWS.map((r) => r.d.veille && r.d.veille.dernier_releve).filter(Boolean).sort().pop() || null;
