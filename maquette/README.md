# Forecastro – front

Globe des signaux, verdict *buzz / tendance* et KPI de veille. Au clic sur un point, le globe se déroule en carte
plate, colorée selon l'intérêt Google par pays ; « Retour au globe » fait l'inverse.
Projet Givaudan AI Innovation Challenge 2026 · thème 3.

**Données réelles** : les 3 JSON de l'API Forecastro, veille du 1er décembre 2026.
**ASTRA est une démonstration** par défaut : réponses par mots-clés, sans LLM. Pour le brancher sur le vrai ASTRA
(`POST /astra`) : `VITE_API_URL=http://127.0.0.1:8001 npm run dev` (ou `npm run build`). L'API doit autoriser
l'adresse du front dans `CORS_ORIGINES` (par défaut : `http://localhost:5173`). Les questions proposées
par ASTRA s'affichent en boutons.

## Voir le front

Double-cliquer sur **`Forecastro.html`** : tout est dans ce fichier. Connexion conseillée pour les polices.

> Ne pas ouvrir `index.html` directement : c'est le fichier source pour Vite, il reste vide sans `npm run dev`.

## Développer

```bash
npm install
npm run dev        # http://localhost:5173
npm run build      # produit dist/index.html, un seul fichier
```

## Mettre à jour les données

Remplacer ou ajouter des JSON dans `src/data/sujets/` (réponse de `GET /resultat/{mot_cle}`), puis `npm run build` et copier
`dist/index.html` vers `Forecastro.html`. Chaque fichier devient un signal. Le front n'appelle pas encore l'API.

## Structure

```
src/
  App.jsx               état, interactions, globe, rendu
  components/Fiche.jsx  la fiche simple d'un signal : verdict, pays, avis, moment, vidéos
  components/Kpis.jsx   tous les chiffres, dans le bloc replié
  data/signals.js       lit les JSON et place les points
  data/sujets/*.json    les données réelles
  lib/format.js         formats d'affichage
  lib/demo.js           ASTRA (démo) et briefs ; le vrai ASTRA est appelé dans App.jsx (askApi)
```

## Règles d'affichage

- Un champ absent du JSON n'est pas affiché ; sa raison est dans « Données non disponibles ».
- Le score du modèle n'est pas un pourcentage : négatif = tendance, positif = buzz. « De justesse » = à moins de 0,2 de 0 ;
  « stable » = moins de 5 % d'écart (choix d'interface). X est seulement dans le bloc replié (10 tweets).
- « Vérifiable » = 24 mois après le décollage. Le point est au centre du pays où l'intérêt Google est maximal.
- « Suivre » est local à la page (perdu au rechargement). L'actualisation du lundi et du jeudi est prévue, pas branchée.
- Les pays sont ceux du JSON ; sur la carte, quelques très petits pays (ex. Singapour) ne sont pas dessinés.
- Les briefs reprennent seulement les données du JSON, sans LLM.

Retirés faute de donnée réelle : % de confiance, raisons du verdict, « ce qui plaît », « ce qui se dit », matières premières,
tension prix, division Taste / Fragrance.

## États prêts à ouvrir

`?screen=` : `accueil`, `signal`, `recherche`, `filtres`, `brief`, `veille`, `suivis`, `replie` (captures dans `docs/captures/`).
