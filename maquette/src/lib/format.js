// Formats d'affichage. Aucune donnée n'est créée ici.
const MOIS = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'];
export const fmtMois = (s, plus = 0) => { const [a, m] = s.split('-').map(Number), k = m - 1 + plus; return MOIS[((k % 12) + 12) % 12] + ' ' + (a + Math.floor(k / 12)); };
export const fmtJour = (s) => { const [a, m, j] = s.split('-').map(Number); return (j === 1 ? '1er' : j) + ' ' + MOIS[m - 1] + ' ' + a; };
export const nb = (x) => Math.round(x).toLocaleString('fr-FR');
export const dec = (x, n = 1) => x.toLocaleString('fr-FR', { maximumFractionDigits: n });
export const pc = (x) => dec(100 * x) + ' %';
export const signe = (x, n = 1) => (x > 0 ? '+' : x < 0 ? '−' : '') + dec(Math.abs(x), n);
export const fmtScore = (x) => (x > 0 ? '+' : '−') + Math.abs(x).toLocaleString('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
// Repère d'affichage (choix d'interface) : près de 0, le verdict est serré.
export const SERRE = 0.2;
export const nettete = (r) => (r.force < SERRE ? 'verdict serré, score proche de 0' : 'verdict net');
// Les dates ISO d'un texte de l'API, écrites en français.
export const datesFr = (t) => t.replace(/\d{4}-\d{2}-\d{2}/g, fmtJour);
