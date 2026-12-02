# API Forecastro : le guide complet

Ce document suffit pour utiliser l'API sans connaître le projet. Il s'adresse à une équipe de
développement et à son assistant IA. Les exemples de réponse sont de vraies réponses de l'API, parfois
raccourcies (`…`), sauf quand « valeurs d'illustration » est indiqué.

**Sommaire** : [1. L'essentiel](#1-lessentiel) · [2. Vocabulaire](#2-vocabulaire) ·
[3. Démarrer](#3-démarrer) · [4. Deux usages : lire et calculer](#4-deux-usages--lire-et-calculer) ·
[5. Les routes](#5-les-routes) · [6. Suivre un calcul](#6-suivre-un-calcul) ·
[7. Le lundi et le jeudi](#7-le-lundi-et-le-jeudi) · [8. Le JSON d'un sujet](#8-le-json-dun-sujet) ·
[9. Afficher les données](#9-afficher-les-données) · [10. Les erreurs](#10-les-erreurs) ·
[11. Code prêt à copier](#11-code-prêt-à-copier) · [12. Coûts et limites](#12-coûts-et-limites) ·
[13. Ce qui a été testé](#13-ce-qui-a-été-testé) · [14. Questions fréquentes](#14-questions-fréquentes)

---

## 1. L'essentiel

Le projet aide une équipe marketing (arômes et parfums) à décider quels aliments et boissons
**à la mode** méritent d'être suivis. Pour chaque sujet (par exemple « banana bread latte »), l'API donne :

1. **Une prédiction** : c'est un **buzz** (l'intérêt va retomber) ou une **tendance** (il va durer).
   Elle vient **uniquement** de la courbe de recherches Google, calculée une fois par sujet.
2. **Une veille** : ce qui se passe en ce moment sur Google, TikTok, Instagram, YouTube et X. Elle est
   remise à jour et **ne change jamais la prédiction**.

Pour **afficher** les résultats dans une application, deux routes suffisent, immédiates et gratuites :

```
GET /sujets                    → la liste des sujets
GET /resultat/{mot_cle}        → tout ce qu'on sait d'un sujet (un JSON)
```

Les routes `POST` servent à **calculer** (lentes, parfois payantes) ; les autres `GET`, à suivre un calcul
ou à vérifier l'état de l'API.

Deux routes répondent en quelques secondes avec un texte rédigé par une IA, à partir des seules données
de la base ([section 5](#5-les-routes)) :

```
POST /astra   → l'assistant : une question en français, une réponse vérifiée
POST /brief   → un brief pour un public (managers, commerciaux, créatifs)
```

**Les 8 règles à retenir** (utile si vous êtes un assistant IA) :

1. Pour afficher, n'appeler que des `GET`. Jamais de `POST` de calcul à l'ouverture d'une page.
2. Un champ peut être **absent** : tester avant de lire, et afficher « donnée non disponible ».
3. `part_…`, `taux_…`, `variation` et `variation_3j` se multiplient par 100 ; **`variation_pts…`, non**.
4. `score` n'est pas une probabilité : positif = buzz, négatif = tendance.
5. Afficher `attention` près du chiffre, et les dates des données.
6. Ne pas comparer les variations de deux sources.
7. Un `POST` de calcul rend un `id` : suivre jusqu'à `termine` ou `erreur`, et tester `resultat.ecarte`.
8. Un seul calcul à la fois : `409` = attendre.

## 2. Vocabulaire

| Mot | Sens |
|---|---|
| Sujet, ou mot-clé (`mot_cle`) | L'aliment ou la boisson, ex. `dot cake` |
| Buzz / tendance | Le verdict : retombe / dure |
| T0 (`t0`) | Le mois où les recherches Google ont décollé, ex. `2026-05` |
| Fenêtre | La partie de la courbe Google donnée au modèle : 3 ans, jusqu'à la fin du 2e mois après T0 (ex. T0 = mai 2026 : jusqu'à fin juillet 2026). Le modèle ne voit rien après |
| Veille, ou relevé | Une collecte de données sur les réseaux, à une date donnée |
| KPI | Un chiffre calculé à partir de la veille |
| Période récente / d'avant | Les deux périodes comparées, par exemple les 7 derniers jours et les 7 d'avant |
| Sujet suivi | Il a une prédiction enregistrée |
| Sujet écarté | L'API refuse de le juger, avec une raison (marque, pas de décollage…) |
| Cycle | Le traitement groupé du lundi ou du jeudi |
| Simulation | L'API dit ce qu'elle ferait, sans rien lancer ni payer |
| Payant | Consomme le crédit de la clé Apify (service de collecte) inscrite dans `.env` |

## 3. Démarrer

Prérequis : **Python 3.13** (pas 3.15). **Google Chrome** est nécessaire seulement pour calculer.

```bash
python3.13 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env                     # les clés ne servent qu'aux calculs
mkdir -p donnees_locales/sorties         # où l'API range ses résultats
cp exemples/*.json donnees_locales/sorties/   # vraies données, pour commencer tout de suite
.venv/bin/uvicorn forecastro.api:app --port 8001
```

| Adresse | Ce qu'on y trouve |
|---|---|
| `http://127.0.0.1:8001/sujets` | La liste des sujets : si elle s'affiche, tout marche |
| `http://127.0.0.1:8001/docs` | Le Swagger : essayer chaque route dans le navigateur |
| `http://127.0.0.1:8001/openapi.json` | La description technique, pour générer un client |
| `http://127.0.0.1:8001/ui/` | Une interface d'exemple (globe, carte, fiche) |

Dans ce guide, l'adresse de base est `http://127.0.0.1:8001` (la machine locale). En production, remplacez-la par
l'adresse où l'API est hébergée : elle n'est hébergée nulle part aujourd'hui.

La racine `/` ne contient rien (404). Sans la copie des exemples, `/sujets` renvoie `[]` : c'est normal.

**Clés du `.env`** (inutiles pour lire) :

| Clé | Sert à |
|---|---|
| `APIFY_TOKEN` | Veille TikTok, Instagram, X (**payant**) |
| `YOUTUBE_API_KEY` | Veille YouTube (gratuit, quota) |
| `GROQ_API_KEY` | LLM (IA de texte) qui classe les textes et vérifie qu'un mot n'est pas une marque (plan gratuit, quota) |
| `FORECASTRO_URL` | Adresse de l'API, utilisée par `food-trend-watch/lundi.py` |
| `DATABASE_URL` | Base PostgreSQL (Neon), accès complet : briefs, et copie des résultats à la fin de chaque cycle |
| `ASTRA_DATABASE_URL` | Même base, rôle `astra_lecture` en lecture seule : ASTRA ne lit que les vues |
| `CORS_ORIGINES` | Adresses des sites autorisés à appeler l'API depuis un navigateur, séparées par des virgules (défaut : `http://localhost:5173,http://127.0.0.1:5173`) |

`GROQ_API_KEY`, `DATABASE_URL` et `ASTRA_DATABASE_URL` sont aussi nécessaires pour `/astra` et `/brief`.
Prendre les adresses **directes** de Neon (sans `-pooler`), avec `sslmode=require`.

**Règles générales.** Tout est en JSON, en UTF-8 ; `detecte_le`, `dernier_releve`, `debut` et `fin` sont en heure UTC. Les `POST` exigent l'en-tête `Content-Type: application/json`. Il n'y a ni
version dans l'adresse, ni pagination, ni **mot de passe**. Pour appeler l'API depuis un navigateur, voir **CORS** dans la [section 10](#10-les-erreurs).

## 4. Deux usages : lire et calculer

| | Lire | Calculer |
|---|---|---|
| Routes | `GET` | `POST` |
| Durée | Immédiate | 1 à 15 minutes par sujet |
| Coût | Gratuit | Gratuit (prédiction) ou payant (veille) |
| Réponse | Le résultat | Un `id`, à suivre ([section 6](#6-suivre-un-calcul)) |
| Qui l'appelle | L'application | Une tâche programmée, ou une personne |

**Une application d'affichage ne doit appeler que des routes `GET`.** Ne liez jamais un `POST` de calcul
à l'ouverture d'une page : chaque visite pourrait dépenser du crédit.

## 5. Les routes

| Route | Rôle | Payant |
|---|---|---|
| `GET /health` | L'API tourne-t-elle ? | non |
| `GET /sujets` | Liste des sujets suivis | non |
| `GET /resultat/{mot_cle}` | JSON complet d'un sujet | non |
| `GET /ecartes` | Sujets écartés et raison | non |
| `GET /forecast/{id}` | Suivre **n'importe quel** calcul (malgré son nom) | non |
| `POST /prediction` | Prédire un sujet | non |
| `POST /veille` | Mettre à jour la veille d'un sujet | **oui** |
| `POST /forecast` | Prédire (si besoin), puis veille | **oui** |
| `POST /cycle/lundi` | Cycle du lundi | **oui**, sauf simulation |
| `POST /cycle/jeudi` | Cycle du jeudi | **oui**, sauf simulation |
| `POST /astra` | Question à l'assistant ASTRA | non (quota Groq) |
| `POST /brief` | Brief pour un public | non (quota Groq) |
| `GET /ui/` | Interface d'exemple | non |

### `GET /health`

```json
{"status": "ok", "modele": true, "en_cours": false}
```
`modele` : le modèle est présent. `en_cours` : un calcul tourne en ce moment.

### `GET /sujets`

```json
[
  {"sujet": "banana bread latte", "categorie": "beverage", "label": "tendance",
   "t0": "2026-01", "detecte_le": "2026-11-30", "dernier_releve": "2026-12-01"},
  {"sujet": "dot cake", "categorie": "food", "label": "buzz",
   "t0": "2026-05", "detecte_le": "2026-12-01", "dernier_releve": "2026-12-01"}
]
```
Trié par nom. `dernier_releve` vaut `null` si le sujet n'a pas encore de veille : c'est le **seul `null` possible** de
l'API. `[]` s'il n'y a aucun sujet.

### `GET /resultat/{mot_cle}`

`GET /resultat/dot%20cake` renvoie le JSON de la [section 8](#8-le-json-dun-sujet). Encodez le mot dans
l'adresse (`encodeURIComponent` en JavaScript). Les majuscules et les accents ne comptent pas,
et un tiret vaut un espace : `Dot-Cake` et `dot cake` sont le même sujet. En revanche, `dotcake` (collé) et `dot cakes` (pluriel)
sont d'**autres** sujets.

`404` si le sujet n'a jamais été prédit, **ou** s'il a été écarté :
```json
{"detail": "aucun résultat enregistré pour ce mot-clé"}
```

### `GET /ecartes`

```json
[{"sujet": "…", "raison": "pas de décollage détecté (règle T0)", "date": "2026-12-01"}]
```
(Forme réelle, valeurs d'illustration.) Raisons possibles :

| Raison (début du texte) | Sens |
|---|---|
| `aucun volume Google Trends` | Personne ne cherche ce mot |
| `pas de décollage détecté` | Pas de montée nette sur 3 mois |
| `pic dans les derniers mois, vague pas encore confirmée` | Trop récent : à réessayer plus tard |
| `base déjà haute avant T0` | Le sujet était déjà connu |
| `courbe saisonnière` | Revient chaque année au même moment |
| `nom de marque (avis du LLM)` | C'est une marque |

### `POST /prediction`

```json
{"mot_cle": "dot cake", "categorie": "food", "refaire": false}
```

| Champ | Obligatoire | Valeurs |
|---|---|---|
| `mot_cle` | oui | 2 à 80 caractères : lettres (accents admis), chiffres, `_`, espaces, `'`, `&`, `-` ; commence par une lettre, un chiffre ou `_` |
| `categorie` | non | `food` ou `beverage` ; sinon déduite par le LLM |
| `refaire` | non | `true` = recalculer même si la prédiction existe (par défaut `false`) |

Environ 1 à 2 minutes. Déjà calculée : renvoyée telle quelle, aussitôt. **`refaire` peut changer T0 et le score**
([section 12](#12-coûts-et-limites)) ; la veille enregistrée est conservée. Si
le sujet est cette fois écarté, l'ancien résultat reste lisible par `GET /resultat`.

### `POST /veille`

```json
{"mot_cle": "dot cake", "mode": "standard"}
```
`mode` : `standard` (par défaut) ou `large` (plus de contenus, plus cher). Remplace la veille précédente,
garde la prédiction. **Si une source tombe en panne ce jour-là, son bloc disparaît du résultat** (il passe dans
`manquants`), même si la veille précédente l'avait. Seule exception : si aucun réseau ne répond, l'ancienne veille est gardée.

`404` si le sujet n'a pas de prédiction :
```json
{"detail": "pas encore de prédiction : appeler d'abord POST /prediction"}
```

### `POST /forecast`

```json
{"mot_cle": "dot cake", "categorie": "food", "mode": "standard"}
```
Prédit si ce n'est pas déjà fait, puis lance la veille. Un sujet écarté s'arrête là, **sans rien payer**.

### `POST /cycle/lundi` et `POST /cycle/jeudi`

Voir la [section 7](#7-le-lundi-et-le-jeudi).

### `POST /astra`

L'assistant répond à une question en français, **uniquement** à partir de la base. Réponse directe
(pas d'`id` à suivre), en quelques secondes : plusieurs échanges avec l'IA.

```json
{"question": "Les gens veulent-ils essayer blanket dumplings ?", "sujet_ouvert": "blanket dumplings"}
```
`question` : 2 à 500 caractères. `sujet_ouvert` (facultatif) : le sujet dont la fiche est affichée ;
« ce sujet » dans la question désigne alors ce mot.

Réponse (vraie, sur la base Neon) :
```json
{
  "reponse": "Oui, **12 %** des commentaires YouTube (sur 100 commentaires analysés) montrent une intention d'essayer, d'acheter ou de refaire les blanket dumplings. …",
  "propositions": [],
  "sources": [{"requete": "SELECT valeur, n FROM v_kpis WHERE … AND indicateur = 'part_intention_6m' LIMIT 1", "nb_lignes": 1}],
  "actions": [{"type": "ouvrir", "sujet": "blanket dumplings"}],
  "verifie": true,
  "en_cache": false
}
```

| Champ | Sens | À faire côté application |
|---|---|---|
| `reponse` | Le texte, en Markdown simple (`**gras**`) | L'afficher |
| `propositions` | 2 ou 3 questions précises, quand la question était floue (sinon `[]`) | Les afficher en **boutons** ; un clic renvoie la question à `/astra` |
| `sources` | Les requêtes lancées sur la base et leur nombre de lignes | Facultatif (« voir les sources ») |
| `actions` | `{"type": "ouvrir", "sujet"}` : la réponse porte sur ce sujet | Ouvrir sa fiche (`GET /resultat/{sujet}`) |
| `verifie` | `true` : chaque nombre du texte vient des données lues | Si `false`, `reponse` est un refus poli : l'afficher tel quel |
| `en_cache` | Réponse déjà donnée pour la même question et les mêmes données, sans appel à l'IA | Rien |

Exemple de question floue : « Quel plat est le plus apprécié ? » → `reponse` explique pourquoi, et
`propositions` vaut par exemple `["Quel sujet a la plus grande part de commentaires positifs sur YouTube ?", …]`.
Hors des données (prix, goût, ventes…), ASTRA répond qu'il n'a pas l'information.

### `POST /brief`

Un brief rédigé par une IA pour un public, à partir des seules données du sujet en base. Réponse directe, en quelques secondes ;
gardé en mémoire tant qu'il n'y a pas de nouvelle veille.

```json
{"mot_cle": "dot cake", "public": "managers", "refaire": false}
```
`public` : `managers`, `commerciaux` ou `creatifs`. `laboratoires` et `supply` répondent `501`
(« Bientôt disponible »). `refaire: true` force une nouvelle rédaction (nouvel appel à l'IA).

Réponse (vraie, raccourcie) :
```json
{
  "sujet": "dot cake",
  "public": "managers",
  "sections": [
    {"titre": "En bref", "points": ["Verdict incertain : le sujet semble en phase de buzz, l'intérêt devrait retomber.", "Le décollage a eu lieu en mai 2026, …"]},
    {"titre": "Les chiffres qui comptent", "points": ["Part des vues prise par la vidéo la plus vue (TikTok) : 63,9 %, n = 25. …"]},
    {"titre": "Risques et incertitudes", "points": ["…"]},
    {"titre": "Recommandation", "points": ["Surveiller de près et lancer un test rapide plutôt que d'engager un investissement long ; …"]}
  ],
  "sources": [{"type": "kpi", "detail": "tiktok : Part des vues prise par la vidéo la plus vue", "date": "2026-12-01"}, …],
  "genere_le": "2026-12-02T14:05:00+00:00",
  "verifie": true,
  "avertissements": ["Verdict serré : le score est proche de 0, buzz et tendance restent possibles."]
}
```

| Public | Sections, dans l'ordre |
|---|---|
| `managers` | En bref · Les chiffres qui comptent · Risques et incertitudes · Recommandation |
| `commerciaux` | Le message à porter · Où en parler · Preuves à montrer · À ne pas promettre |
| `creatifs` | L'univers du sujet · Ce que les gens aiment ou reprochent · Formats et plateformes qui marchent · Pistes créatives |

Afficher `avertissements` à côté du brief. Un point dont un nombre n'a pas pu être vérifié est **retiré**
et signalé dans `avertissements` ; une section vide affiche « Pas assez de données vérifiées pour cette section. »
`sources[].url` n'existe que pour les contenus (vidéos).

## 6. Suivre un calcul

Tous les `POST` de calcul répondent **tout de suite**, code `202` :
```json
{"id": "2c720cb818f3", "suivi": "/forecast/2c720cb818f3"}
```

`suivi` est un chemin, à ajouter à l'adresse de base. Interrogez ensuite `GET /forecast/{id}` toutes les 5 à 30 secondes :

| `statut` | Champs présents | À faire |
|---|---|---|
| `en_cours` | `mot_cle`, `etape` (texte, parfois absent au début) | Attendre |
| `termine` | `mot_cle`, `resultat`, `etape` (parfois absent) | Lire `resultat` |
| `erreur` | `mot_cle`, `erreur` (texte), `etape` (parfois absent) | Afficher l'erreur |

```json
{"statut": "en_cours", "mot_cle": "dot cake", "etape": "tiktok"}
```
```json
{"statut": "erreur", "mot_cle": "blanket dumplings", "etape": "google trends : jours et régions",
 "erreur": "TrendsIndisponible : Google Trends : HTTP 429 après 3 essais"}
```

`resultat` dépend du calcul :

| Calcul | Contenu de `resultat` |
|---|---|
| `/prediction`, `/veille`, `/forecast` | Le JSON du sujet ([section 8](#8-le-json-dun-sujet)) |
| `/prediction` ou `/forecast`, sujet écarté | `{"sujet": "…", "ecarte": true, "raison": "…"}`, avec `statut` = `termine` |
| `/cycle/…` | Le bilan du cycle ([section 7](#7-le-lundi-et-le-jeudi)) |

**Testez donc `resultat.ecarte` avant de lire `resultat.prediction`.**

- `etape` est un texte libre, destiné à une personne : affichez-le, mais ne vous en servez pas dans le code.
- **Un seul calcul à la fois** pour toute l'API. Un deuxième `POST` de calcul reçoit `409` : attendez que le premier finisse.
- Les `id` sont **oubliés au redémarrage** de l'API (`404`), mais les résultats enregistrés restent. Si un `id` est perdu,
  regardez `GET /resultat/{mot_cle}`.
- Un calcul en cours s'arrête si l'API s'arrête.

## 7. Le lundi et le jeudi

Le projet prévoit deux rendez-vous par semaine. **L'API contient la logique ; l'heure de déclenchement
est à programmer par le tech** (exemple de cron dans le [README](../README.md)).

```
LUNDI   food-trend-watch/lundi.py --reel
          trouve les mots nouveaux → cycle_lundi.json → POST /cycle/lundi
JEUDI   POST /cycle/jeudi
```

| Mot | Lundi | Jeudi |
|---|---|---|
| Nouveau | Prédiction, puis veille s'il n'est pas écarté | – |
| Écarté avant, de nouveau dans la liste | Nouvel essai | – |
| Déjà suivi, **même absent de la liste** | Veille | Veille |

### `POST /cycle/lundi`

```json
{"mots": ["cloud cake", "dot cake"], "mode": "standard", "simulation": false}
```
`mots` est obligatoire (500 au plus, des textes simples) et peut être vide. `mode` et `simulation` sont facultatifs.
**Un cycle paie une veille par sujet suivi et par mot nouveau non écarté.** `lundi.py` n'envoie que `mots`, donc en mode `standard`.

### `POST /cycle/jeudi`

```json
{"mode": "standard", "simulation": false}
```
Le corps minimal est `{}`.

### Simuler (gratuit, sans calcul)

Avec `"simulation": true`, la réponse est immédiate (code `200`, pas d'`id`). Pour
`{"mots": ["Cloud Cake", "dot cake", "!x"], "simulation": true}` :
```json
{"jour": "lundi", "nouveaux": ["cloud cake"], "dont_deja_ecartes": [],
 "a_actualiser": ["banana bread latte", "dot cake"], "invalides": ["!x"]}
```
`invalides` : mots refusés, car ils ne respectent pas le format du champ `mot_cle` (attention aux tirets typographiques `‑` : seul `-` est admis).

### Le bilan (dans `resultat`, une fois `termine`)

```json
{"jour": "lundi", "debut": "2026-12-07T05:00:00+00:00",
 "nouveaux": [{"sujet": "cloud cake", "label": "buzz"}],
 "actualises": ["banana bread latte", "dot cake"],
 "ecartes": [{"sujet": "…", "raison": "…"}],
 "erreurs": [{"sujet": "…", "etape": "prediction", "raison": "…"}],
 "fin": "2026-12-07T05:40:00+00:00"}
```
(Forme réelle, valeurs d'illustration.) `etape` vaut `lecture`, `prediction` ou `veille`. Les mots passent **un par un** ;
une erreur sur l'un n'arrête pas les autres. Un cycle peut donc finir en `termine` **avec** des `erreurs` : lisez toujours cette liste.

## 8. Le JSON d'un sujet

Exemples complets : [banana_bread_latte.json](../exemples/banana_bread_latte.json),
[dot_cake.json](../exemples/dot_cake.json),
[blanket_dumplings.json](../exemples/blanket_dumplings.json).

```
sujet, categorie, detecte_le
prediction   → le verdict
veille       → les chiffres des réseaux (absent si pas encore lancée)
manquants    → ce qui n'a pas pu être calculé, et pourquoi
```

**Règle d'or : un champ qu'on ne sait pas calculer est ABSENT.** Il n'y a jamais de `null`, de `0` de
remplacement ni de valeur inventée, et la raison figure dans `manquants`. Testez donc toujours
l'existence d'un champ avant de l'afficher.

### Racine

| Champ | Type | Toujours là | Sens |
|---|---|---|---|
| `sujet` | texte | oui | Mot-clé en minuscules |
| `categorie` | `food` / `beverage` | oui | Aliment / boisson |
| `detecte_le` | date `AAAA-MM-JJ` | oui | Jour de la première prédiction |
| `prediction` | objet | oui | Voir ci-dessous |
| `veille` | objet | non | Absent tant qu'aucune veille n'a été faite |
| `manquants` | liste | oui | Peut être vide |

### `prediction`

```json
{"label": "buzz", "score": 0.147, "t0": "2026-05", "fenetre": "hebdo 3 ans, fin T0+2"}
```

| Champ | Sens |
|---|---|
| `label` | `buzz` ou `tendance` |
| `score` | Positif = buzz, négatif = tendance. Plus il est loin de 0, plus le verdict est tranché. **Ce n'est ni une probabilité ni un pourcentage.** |
| `t0` | Mois du décollage, `AAAA-MM` |
| `fenetre` | Texte fixe : la courbe utilisée |
| `avertissements` | Liste de textes, **présente seulement s'il y en a** |

Repère : `banana bread latte` = −1,433 (tendance nette) ; `dot cake` = +0,147 (buzz de justesse).

### `veille`

| Champ | Type | Sens |
|---|---|---|
| `dernier_releve` | date | Jour de la collecte |
| `nb_releves` | entier | Nombre de jours de collecte pour ce sujet |
| `kpis` | objet | Un bloc par source, **chacun peut manquer** |
| `top_videos` | liste | Au plus 10 vidéos de moins de 2 ans, les plus vues d'abord |

### Champs communs aux blocs de `kpis`

| Champ | Sens | Exemple |
|---|---|---|
| `n` | Contenus de la période récente (Instagram : **tous** les Reels lus) | `25` |
| `n_precedent` | Contenus de la période d'avant | `17` |
| `valeur_avant` | Valeur de la période d'avant | `156752` |
| `variation` | Évolution relative : `0.125` = **+12,5 %** | `-0.26` |
| `variation_pts` | Écart en **points**, déjà sur 100 : `9.14` = **+9,14 points** | `-0.48` |
| `comparaison` | Les deux périodes, en toutes lettres | |
| `attention` | Le piège de lecture, **à afficher près du chiffre** | |

Les champs `part_…` et `taux_…` vont de 0 à 1 : `0.37` = 37 %. **Multipliez-les par 100, mais pas `variation_pts`.**

### `kpis.google_trends` (toujours présent dans une veille)

| Champ | Sens |
|---|---|
| `interet_moyen_3j` | Intérêt moyen des 3 derniers jours complets, de 0 à 100 (100 = le pic des 3 derniers mois) |
| `valeur_avant` | Le même, pour les 3 jours d'avant |
| `variation_3j` | Évolution relative |
| `comparaison` | Les deux groupes de dates |
| `region_top` | `{"region": "United Kingdom", "iso": "GB"}` : le pays où l'on cherche le plus ce mot |
| `regions` | Liste triée `{"region", "iso", "interet"}`, sur les 3 derniers mois |

`interet` va de 1 à 100 et est **relatif** : 100 = le pays où ce mot pèse le plus dans les recherches, ce n'est pas un nombre de recherches.
`iso` est le code pays à 2 lettres. Un pays absent de la liste n'a pas assez de recherches. Les noms sont en anglais ; pour le français :
`new Intl.DisplayNames(["fr"], {type: "region"}).of("GB")` donne « Royaume-Uni ».
Ce bloc n'a en général pas de champ `attention` (les 5 autres en ont un). Exception actuelle : `blanket dumplings`, dont les pays
sont donnés sur **12 mois** parce que 3 mois donnaient trop peu de recherches ; son `attention` le dit.

### `kpis.tiktok` — 7 derniers jours / 7 jours d'avant

| Champ | Sens |
|---|---|
| `vues_nouvelles_videos_7j` | Total des vues des vidéos publiées sur 7 jours |
| `variation`, `valeur_avant` | Pour ce total |
| `plafond_atteint` | `true` = il y avait sans doute plus de vidéos que la limite demandée |
| `concentration.part_vues_top_video` | Part des vues prise par la vidéo la plus vue : élevé = une seule vidéo virale |
| `enregistrements.taux_enregistrement` | Enregistrements / vues |
| `concentration` et `enregistrements` | Ont chacun leurs `variation_pts` et `valeur_avant` |

Les variations n'existent qu'avec au moins 20 vidéos dans chaque période.

### `kpis.instagram` — 90 jours / 90 jours d'avant

| Champ | Sens |
|---|---|
| `reels_populaires_90j` | Parmi les Reels qu'Instagram met en avant sur le hashtag, ceux publiés depuis 90 jours |
| `part_reels_recents_90j` | Leur part parmi **tous** les Reels lus (`n`) |
| `n_precedent`, `valeur_avant` | Ceux publiés 90 à 180 jours avant |
| `variation` | Évolution relative |

### `kpis.youtube` — 6 mois / 6 mois d'avant

| Champ | Sens |
|---|---|
| `taux_engagement_6m` | (J'aime + commentaires) / vues |
| `variation_pts`, `valeur_avant` | Pour ce taux |

### `kpis.youtube_commentaires` — 6 mois / 6 mois d'avant

Commentaires classés par un LLM, 100 au plus par période.

| Champ | Sens |
|---|---|
| `part_positifs_6m` | Aiment |
| `part_negatifs_6m` | N'aiment pas (le reste est neutre) |
| `part_intention_6m` | Veulent tester, acheter ou refaire, ou demandent la recette ou où en trouver |
| `variation_pts_positifs`, `…_negatifs`, `…_intention` | Écart en points |
| `valeur_avant_positifs`, `…_negatifs`, `…_intention` | Valeur d'avant |

L'intention est **indépendante** du positif et du négatif : ces trois parts ne s'additionnent pas.

### `kpis.x` (Twitter)

| Champ | Sens |
|---|---|
| `part_avis` | Part de tweets donnant un avis personnel (et non une annonce ou une actualité) |
| `variation_pts`, `valeur_avant` | Comparé à une recherche sur les 7 à 14 jours d'avant |

10 tweets par groupe au plus : très fragile.

### `top_videos`

```json
{"plateforme": "youtube", "url": "https://www.youtube.com/watch?v=G20oGtkLHs8",
 "vues": 36025222, "publiee_le": "2026-06-02", "vues_par_jour": 197408}
```
`plateforme` : `tiktok`, `instagram` ou `youtube`. `vues_par_jour` : vues / jours depuis la publication.
L'`url` vient des plateformes : ouvrez-la dans un nouvel onglet, avec `rel="noopener noreferrer"`.

### `manquants`

```json
[{"champ": "tiktok.variation",
  "raison": "25 et 17 vidéos par période, minimum 20 (recherche TikTok instable)"}]
```
`champ` est le chemin du champ absent **à l'intérieur de `kpis`** (`tiktok.variation`), un nom de bloc (`x`) si toute la source manque,
ou `veille` si elle n'a jamais été lancée.

## 9. Afficher les données

| Donnée | Conseil |
|---|---|
| Verdict | `buzz` / `tendance`, avec le mois de T0 |
| Score | Écrire « positif = buzz, négatif = tendance » ; **jamais en %**. Près de 0 : écrire « de justesse » |
| Point sur le globe | `google_trends.region_top.iso` (centre du pays : il n'y a pas de ville) |
| Carte de chaleur | `google_trends.regions` (`iso` + `interet`) ; pays absent = gris |
| Variation | `variation × 100` en %, `variation_pts` en points, **avec** `valeur_avant` et `comparaison` |
| `attention` | Toujours près du chiffre |
| Petit échantillon | Afficher `n` et `n_precedent` |
| Champ absent | Écrire « donnée non disponible », avec la raison de `manquants` |
| Dates | `detecte_le` et `dernier_releve` : dire que les données datent de ce jour |

**À ne pas faire :**
- Comparer les variations de deux sources : elles n'ont pas la même durée.
- Présenter la veille comme une preuve du verdict : les deux sont indépendants.
- Transformer un champ absent en `0`.
- Afficher les textes de l'API en HTML brut : utilisez du texte simple (`textContent`).

## 10. Les erreurs

| Code | Quand | Réponse | Que faire |
|---|---|---|---|
| `200` | Lecture ou simulation réussie | Le résultat | – |
| `202` | Calcul accepté | `{"id", "suivi"}` | Suivre ([section 6](#6-suivre-un-calcul)) |
| `404` | Sujet ou `id` inconnu, ou pas de prédiction | `{"detail": "texte"}` | Vérifier le mot, ou `/ecartes` |
| `409` | Un calcul tourne déjà | `{"detail": "un calcul est déjà en cours"}` | Attendre, ne pas insister |
| `422` | Corps invalide | `{"detail": [{"loc": […], "msg": "…"}]}` | Corriger la demande |
| `501` | `/brief` pour `laboratoires` ou `supply` | `{"detail": "Bientôt disponible : …"}` | Afficher « Bientôt disponible » |
| `503` | `/astra` ou `/brief` : IA saturée ou base injoignable | `{"detail": "LLM saturé, réessayez dans une minute"}` | Afficher le texte, proposer de réessayer |

**Attention : `detail` est un texte pour 404, 409, 501 et 503, mais une liste pour 422.**

Pour `/brief`, `404` veut dire : sujet absent de la base, ou écarté (la raison est dans `detail`).

Un calcul qui échoue ne renvoie **pas** de code d'erreur : `GET /forecast/{id}` répond `200` avec `"statut": "erreur"`.
Textes fréquents (le début du texte de `erreur`) :

| Erreur | Sens | Que faire |
|---|---|---|
| `TrendsIndisponible` | Google Trends bloque (429), rien n'a été payé | Attendre au moins une heure, puis relancer |
| `LLMEchec` | Groq indisponible pendant la prédiction | Réessayer plus tard |
| `VeilleVide` | Aucun réseau n'a répondu | La veille précédente est gardée |

Pendant une veille, la panne d'**une** source ne bloque pas les autres : elle va dans `manquants`.

### CORS : l'application est sur une autre adresse que l'API

L'API n'autorise que les adresses listées dans `CORS_ORIGINES` (`.env`), en `GET` et `POST`. Par défaut :
`http://localhost:5173` et `http://127.0.0.1:5173`. Pour une autre adresse, par exemple `https://app.exemple.fr`,
l'ajouter dans `CORS_ORIGINES` et redémarrer l'API. Sinon, le navigateur **bloquera** l'appel. Autre solution :
**passer par le serveur de l'application** (proxy). Exemple avec Vite, dans `vite.config.js` :
   ```js
   export default {
     server: {
       proxy: {
         "/api": {
           target: "http://127.0.0.1:8001",
           changeOrigin: true,
           rewrite: (p) => p.replace(/^\/api/, ""),
         },
       },
     },
   };
   ```
   L'application appelle alors `/api/sujets`.

## 11. Code prêt à copier

### Types TypeScript

```ts
type Sujet = {
  sujet: string; categorie: "food" | "beverage"; label: "buzz" | "tendance";
  t0: string; detecte_le: string; dernier_releve: string | null;
};
type Manquant = { champ: string; raison: string };
type Comparaison = { comparaison?: string; attention?: string };
type Part = { variation_pts?: number; valeur_avant?: number };

type Resultat = {
  sujet: string; categorie: "food" | "beverage"; detecte_le: string;
  prediction: {
    label: "buzz" | "tendance"; score: number; t0: string; fenetre: string; avertissements?: string[];
  };
  veille?: {
    dernier_releve: string; nb_releves: number;
    kpis: {
      google_trends: {
        interet_moyen_3j?: number; valeur_avant?: number; variation_3j?: number; comparaison?: string; attention?: string;
        region_top?: { region: string; iso: string };
        regions?: { region: string; iso: string; interet: number }[];
      };
      tiktok?: Comparaison & {
        vues_nouvelles_videos_7j: number; n: number; n_precedent: number; plafond_atteint: boolean;
        variation?: number; valeur_avant?: number;
        concentration?: Part & { part_vues_top_video: number };
        enregistrements?: Part & { taux_enregistrement: number };
      };
      instagram?: Comparaison & {
        reels_populaires_90j: number; part_reels_recents_90j: number; n: number; n_precedent: number;
        variation: number; valeur_avant: number;
      };
      youtube?: Comparaison & Part & { taux_engagement_6m: number; n: number; n_precedent: number };
      youtube_commentaires?: Comparaison & {
        n: number; n_precedent: number;
        part_positifs_6m: number; part_negatifs_6m: number; part_intention_6m: number;
        variation_pts_positifs?: number; variation_pts_negatifs?: number; variation_pts_intention?: number;
        valeur_avant_positifs?: number; valeur_avant_negatifs?: number; valeur_avant_intention?: number;
      };
      x?: Comparaison & Part & { part_avis: number; n: number; n_precedent?: number };
    };
    top_videos: {
      plateforme: "tiktok" | "instagram" | "youtube"; url: string; vues: number;
      publiee_le: string; vues_par_jour: number;
    }[];
  };
  manquants: Manquant[];
};

type SujetEcarte = { sujet: string; ecarte: true; raison: string };
type ReponseAstra = {
  reponse: string; propositions: string[]; verifie: boolean; en_cache: boolean;
  sources: { requete: string; nb_lignes: number }[];
  actions: { type: "ouvrir"; sujet: string }[];
  non_justifies?: string[];
};
type Brief = {
  sujet: string; public: "managers" | "commerciaux" | "creatifs";
  sections: { titre: string; points: string[] }[];
  sources: { type: "kpi" | "prediction" | "regions" | "contenu" | "commentaires"; detail: string; date?: string; url?: string }[];
  genere_le: string; verifie: boolean; avertissements: string[];
};
type Suivi = {
  statut: "en_cours" | "termine" | "erreur"; mot_cle: string;
  etape?: string; erreur?: string; resultat?: unknown;
};
```

### Afficher tous les sujets (JavaScript)

```js
const API = "http://127.0.0.1:8001"; // ou "/api" derrière un proxy

async function lire(chemin) {
  const r = await fetch(API + chemin);
  if (!r.ok) {
    const { detail } = await r.json();
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return r.json();
}

const sujets = await lire("/sujets");
const resultats = await Promise.all(
  sujets.map((s) => lire("/resultat/" + encodeURIComponent(s.sujet)))
);
for (const r of resultats) {
  const pays = r.veille?.kpis.google_trends.region_top?.iso ?? "non disponible";
  console.log(r.sujet, r.prediction.label, r.prediction.t0, pays);
}
```

### Lancer un calcul et le suivre (JavaScript)

À exécuter côté serveur ou par une personne, **jamais** à l'ouverture d'une page. `/prediction` est gratuite,
`/veille` et `/forecast` sont payantes.

```js
async function calculer(chemin, corps) {
  const r = await fetch(API + chemin, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corps),
  });
  if (r.status !== 202) throw new Error(`HTTP ${r.status} : ${await r.text()}`);
  const { id } = await r.json();
  for (;;) {
    const s = await lire("/forecast/" + id);
    if (s.statut === "termine") return s.resultat; // tester resultat.ecarte
    if (s.statut === "erreur") throw new Error(s.erreur);
    await new Promise((ok) => setTimeout(ok, 5000));
  }
}

const res = await calculer("/prediction", { mot_cle: "dot cake" });
console.log(res.ecarte ? "écarté : " + res.raison : res.prediction.label);
```

### En ligne de commande

```bash
curl http://127.0.0.1:8001/sujets
curl http://127.0.0.1:8001/resultat/dot%20cake
curl -X POST http://127.0.0.1:8001/cycle/lundi -H 'Content-Type: application/json' \
     -d '{"mots": ["cloud cake"], "simulation": true}'
```

## 12. Coûts et limites

**Coûts** (une veille) :

| | `standard` | `large` |
|---|---|---|
| Plafond prévu par veille | 0,70 $ | 2 $ |
| Mesuré | jamais exécuté en réel | environ 0,45 $ (hors échec) |

- Plafond de 4,50 $ par mois (`MOIS_MAX` dans `forecastro/sources/apify.py`) : au-delà, les sources payantes vont dans
  `manquants`. Le même jour (heure UTC) et dans le même mode, les données déjà collectées sont réutilisées, sans nouveau coût.
- L'offre Apify gratuite (5 $ par mois) **ne suffit pas** au rythme lundi/jeudi. X y est en principe limité à 5 lancements par
  mois, et une veille en utilise 2.

**Durées mesurées** : prédiction 76 s ; veille `large` 11 min. Plus si Google ou Groq saturent.

**ASTRA et briefs** : quota gratuit Groq (clé du `.env`). Mesuré : 2 000 à 9 000 jetons par question ASTRA,
environ 5 000 par brief. Les réponses déjà données sont réutilisées sans appel (ASTRA : en mémoire, perdu au
redémarrage ; briefs : fichiers, jusqu'à la prochaine veille). Si le quota est épuisé : `503`.

**Fiabilité, à connaître avant d'afficher :**

| Limite | Détail |
|---|---|
| Modèle | AUC 0,97 (qualité de tri, 1 = parfait) sur 45 sujets, dont seulement 10 buzz : encourageant, pas définitif |
| T0 sensible | Google recalcule ses valeurs : `banana bread latte` a donné T0 = 2026-01, puis 2025-06 le lendemain. Verdict identique. Une prédiction enregistrée ne bouge plus, sauf `refaire` |
| Convention de T0 | T0 = 1er des 3 mois au-dessus du seuil. Dans l'entraînement, 6 sujets sur 45 utilisent encore le 3e mois |
| TikTok | La recherche ne rend pas toujours les mêmes vidéos ; les récentes ont eu moins de temps pour faire des vues |
| Classement par LLM | Les chiffres dépendent du modèle : deux modèles d'accord à 81 % sur le sentiment, 97 % sur l'intention (100 commentaires) |
| Petits échantillons | X : 10 tweets. Commentaires : 100, soit environ ±10 points |
| Instagram | Seulement les Reels mis en avant |
| Google Trends | Accès non officiel : blocages possibles, 18 s entre deux requêtes |

**Sécurité avant toute mise en ligne :** l'API n'a **pas de mot de passe**. Ses `POST` de calcul dépensent la clé Apify,
et `/astra` et `/brief` le quota Groq, de leur propriétaire. Ajoutez une authentification avant de l'exposer sur internet.
ASTRA, lui, ne peut ni écrire ni lire les tables : son rôle de base ne voit que les vues, en lecture seule, 5 s au plus par requête.

**Où sont les données :** dans `donnees_locales/` (hors git) sur la machine qui fait tourner l'API, puis copiées dans la base
PostgreSQL (Neon) à la fin de chaque cycle, si `DATABASE_URL` existe. ASTRA et les briefs ne lisent que la base.
Description de la base : [BASE_DE_DONNEES.md](BASE_DE_DONNEES.md).
`sorties/` contient un JSON par sujet (ce que lit `/resultat`), `releves/` un résumé de chaque veille (sans route), `brut/` les
données collectées, `cycles/` les bilans.

## 13. Ce qui a été testé

| Élément | État |
|---|---|
| Prédiction, réelle | 3 sujets |
| Veille `large`, réelle, de bout en bout | 3 sujets (`banana bread latte`, `dot cake`, `blanket dumplings`) |
| `/prediction` et `/veille` par l'API, réels | Oui (`dot cake`, `blanket dumplings`) |
| Mode `standard` | Jamais exécuté en réel |
| `/cycle/lundi` et `/cycle/jeudi` | Tests automatiques et simulation ; **jamais exécutés en réel**, faute de budget |
| Interface `/ui/` | Chrome, bureau et format téléphone |
| `/astra`, réel | 5 questions (simple, floue, hors données, KPI, pays), puis 1 sur la base Neon |
| `/brief`, réel | `managers` sur `dot cake`, base Neon ; `commerciaux` et `creatifs` : tests automatiques seulement |

Tests : `.venv/bin/python -m pytest`

## 14. Questions fréquentes

**Quelle route pour avoir le JSON de tous les sujets ?** `GET /sujets`, puis `GET /resultat/{mot_cle}` pour chacun. Il n'y a pas de route qui renvoie tout.

**Pourquoi un sujet renvoie-t-il 404 ?** Il n'a jamais été prédit, ou il a été écarté (voir `/ecartes`), ou le mot est écrit autrement (pluriel).

**Pourquoi un champ manque-t-il ?** Voir `manquants` : ce n'est pas un bug.

**Pourquoi `dernier_releve` est-il ancien ?** Rien ne se met à jour seul : il faut une veille ou un cycle.

**Peut-on suivre l'évolution d'un sujet dans le temps ?** Pas par une route dédiée : seule la dernière veille est servie. L'historique des KPI est dans la base (vue `v_historique`), et ASTRA peut y répondre.

**ASTRA invente-t-il des chiffres ?** Chaque nombre de sa réponse est comparé aux données lues ; s'il n'y est pas, ASTRA refuse de répondre (`verifie: false`). Les phrases sans nombre ne sont pas vérifiées automatiquement.

**La veille peut-elle changer le verdict ?** Non, jamais.

**Faut-il des clés pour afficher les données ?** Non, seulement pour calculer, et pour `/astra` et `/brief`.
