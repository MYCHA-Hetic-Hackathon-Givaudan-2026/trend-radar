# Contrat entre la Partie 1 (signaux) et la Partie 2 (validation / prédiction)

**Partie 1 (Hakim)** produit les fichiers ci-dessous.
**Partie 2 (binôme)** les lit pour récupérer les courbes Google Trends / YouTube et prédire.

Règle : **le format ne change pas sans prévenir l'autre.** Seul le contenu change.

> **Depuis le 01/12/2026, la Partie 2 lit `data/output/candidates_for_part2.json` (fichier 5).**
> Tous les fichiers ne contiennent plus que des sujets **nouveaux ou en émergence** : les termes
> installés, saisonniers, les marques seules et les catégories vagues sont écartés dans
> `trends_rejected.json` avec `exclusion_reason`. Le format de `trends.json` n'a pas changé.

---

## Fichier 1 : `data/output/trends.json` (la référence)

Une **liste** d'objets, triée du signal le plus fort au plus faible.

```json
[
  {
    "name": "Strawberry Matcha",
    "category": "beverage",
    "description": "Boisson associant matcha et fraise",
    "google_trends_keywords": ["strawberry matcha", "matcha fraise"],
    "youtube_keywords": ["strawberry matcha"],
    "sources": ["instagram", "tiktok", "twitter"],
    "source_count": 3,
    "mention_count": 4,
    "evidence_ids": [1, 5, 12, 30],
    "evidence_urls": ["https://..."],
    "reason": "Cité sur 3 plateformes indépendantes cette semaine",
    "status": "pending_google_trends",
    "detected_at": "2026-12-01T10:00:00+00:00"
  }
]
```

| Champ | Type | Sens |
|---|---|---|
| `name` | texte | Nom canonique de la tendance (anglais) |
| `category` | `"food"` ou `"beverage"` | Type de produit |
| `description` | texte | Courte description (français) |
| `google_trends_keywords` | liste de textes | **Mots-clés à chercher dans Google Trends** (minuscules) |
| `youtube_keywords` | liste de textes | Mots-clés à chercher dans Google Trends → Recherche YouTube |
| `sources` | liste | Plateformes où le signal a été vu (**recalculé en Python**, pas déclaré par le LLM). Valeurs possibles : `tiktok`, `instagram`, `twitter`, `food_trend_radar`, `news_rss`, `reddit`, `wikipedia_check` |
| `source_count` | entier | Nombre de plateformes différentes (toujours ≥ 2 dans `trends.json`) |
| `mention_count` | entier | Nombre de publications qui en parlent |
| `evidence_ids` / `evidence_urls` | listes | Preuves (traçabilité) |
| `reason` | texte | Pourquoi le LLM l'a retenue |
| `status` | texte | `"pending_google_trends"` → **à toi de le passer à `"validated"` ou `"excluded"`** |
| `detected_at` | date ISO | Date de détection |
| `wikipedia_check` | objet, **optionnel** | Présent seulement si le contre-check Wikipédia a été tenté (voir ci-dessous) |
| `ce_qui_se_dit` | texte, **NOUVEAU, optionnel** | Résumé en français (2 phrases max) de ce que disent les publications justificatives (goût, usage, contexte). Écrit par le LLM à partir des SEULS textes de `evidence_ids`, sans pseudo ni nom de personne. Vaut `"Pas assez d'informations"` si les publications ne disent rien d'utile (ex. preuves uniquement statistiques Wikipédia) |
| `origine` | objet, **NOUVEAU, optionnel** | D'où vient le signal : `{"langues": ["en"], "regions": ["Royaume-Uni"], "methode": "deduit_des_publications"}`. `langues` = codes ISO détectés dans les textes (langdetect) ; `regions` = pays/régions **écrits en toutes lettres** dans les textes (jamais devinés, liste vide si aucun) |

> **Ajout du 30/11/2026 (`enrich.py`) :** `ce_qui_se_dit` et `origine` sont **nouveaux** et **optionnels pour la Partie 2** (utiles pour la maquette Forecastro : écran « détail d'un signal » et globe).
> **Aucun champ existant n'a changé** (ni nom, ni catégorie, ni sources, ni mentions, ni preuves, ni mots-clés) : c'est vérifié automatiquement par `enrich.py` contre une sauvegarde.
> Ils sont présents dans `trends.json` **et** `watchlist.json`.

### Source `wikipedia_check` (ajoutée le 30/11/2026)

Une tendance vue sur **1 seule** source gagne la source `"wikipedia_check"` si sa page Wikipédia anglaise
a **≥ +10 %** de vues par jour sur les 14 derniers jours, par rapport aux 4 semaines d'avant
(API officielle Wikimedia Pageviews). Le détail est dans le champ optionnel :

```json
"wikipedia_check": {
  "page": "Pumpkin pie",
  "recent_avg_daily_views": 680,
  "baseline_avg_daily_views": 342,
  "growth_pct": 98.7,
  "period": "2026-10-19..2026-11-29"
}
```

Si le contrôle n'a pas pu se faire, l'objet contient `"skipped"` avec la raison.
Pas appliqué quand la seule source est `food_trend_radar` (même signal Wikipédia, on ne le compte pas deux fois).

## Fichier 2 : `data/output/google_trends_keywords.json` (raccourci)

Juste la liste de tous les mots-clés, sans doublon :

```json
["matcha fraise", "protein coffee", "proffee", "strawberry matcha"]
```

## Fichier 3 : `data/output/trends_rejected.json` (pour info)

Les tendances proposées par le LLM mais **écartées** par la vérification (aucune preuve réelle, preuves inventées, pas de mot-clé…), avec `reject_reason`. Tu n'as pas à les traiter.

**Ajout du 01/12/2026 — champ `exclusion_reason`** : présent quand un sujet est écarté parce qu'il
ne peut pas montrer une **nouvelle** vague sur Google Trends (règle de T0 de la Partie 2). Dans ce cas
`reject_reason` vaut `"pas une tendance nouvelle (la Partie 2 exige une nouvelle vague)"` et
`exclusion_reason` commence par la catégorie :

| Début de `exclusion_reason` | Sens | Exemples |
|---|---|---|
| `terme installé : …` | connu depuis longtemps | tiramisu, matcha, hot chocolate, sourdough |
| `saisonnier : …` | revient chaque année (fête, saison) | pumpkin pie, peppermint bark, Thanksgiving |
| `marque : …` | marque, **marque + produit**, édition limitée d'une marque ou d'une enseigne | Red Bull Pink Mojito, Coca-Cola Hemp Flavor, Alani Winter Wonderland, Panda Express Rangoon Nachos |
| `trop générique : …` | catégorie vague | dessert, snack |
| `mot-clé inutilisable : …` | 1er mot-clé hors règle Forecastro (voir fichier 6) | `#cloudcake`, 5 mots ou plus |

Le classement est fait par le LLM, avec un filet de sécurité en Python (listes `SEASONAL_TERMS`,
`ESTABLISHED_TERMS` et `BRAND_TERMS` dans `config.py`, signalé par « (filtre Python) » dans la raison).
Depuis le 01/12/2026 (après-midi), `marque seule : …` est remplacé par `marque : …` (catégorie élargie).
Quand le mot-clé est en cause, `reject_reason` vaut `"mot-clé inutilisable"`.

## Fichier 4 : `data/output/watchlist.json` (à surveiller, ajouté le 30/11/2026)

Les tendances vues sur **une seule source** (même après le contre-check Wikipédia).
**Même format exact que `trends.json`**, avec `"status": "watch_single_source"` et `source_count` = 1.

Ce ne sont **pas** des tendances retenues : elles ne respectent pas la règle des 2 sources.
Tu peux les tester dans Google Trends si tu as du temps, mais `trends.json` reste la référence.
Si l'une d'elles réapparaît sur une 2e source lors d'une prochaine collecte, elle passera dans `trends.json`.

## Fichier 5 : `data/output/candidates_for_part2.json` (**à lire par la Partie 2**, ajouté le 01/12/2026)

= `trends.json` **puis** `watchlist.json`, après le filtre « nouveauté », en ne gardant que les sujets
au **signal minimal : `source_count >= 2` OU `mention_count >= 2`** (règle ajoutée le 01/12/2026).
Les sujets plus faibles (1 source et 1 mention) restent seulement dans `watchlist.json`.
**Même format exact que `trends.json`** (mêmes champs, y compris `ce_qui_se_dit` et `origine` après
`python enrich.py`). Le champ `status` indique d'où vient chaque sujet :

| `status` | Vient de | Signification |
|---|---|---|
| `"pending_google_trends"` | `trends.json` | sujet nouveau vu sur **≥ 2 sources** (signal le plus solide) |
| `"watch_single_source"` | `watchlist.json` | sujet nouveau vu sur **1 seule source** (signal plus faible) |

Ordre : d'abord tous les `pending_google_trends`, puis les `watch_single_source`.
Comme pour `trends.json`, c'est à toi de passer `status` à `"validated"` ou `"excluded"` après Google Trends.
Le fichier est recréé à chaque `python analyze.py` et `python enrich.py` : ne l'édite pas à la main côté Partie 1.

**Ce qui est garanti dans ce fichier (01/12/2026)** :
- `google_trends_keywords` : tous en minuscules, tirets spéciaux (U+2010 à U+2015) remplacés par `-`,
  apostrophes typographiques par `'`. Le **1er** est celui à taper dans Google : 1 à 4 mots, sans
  marque, conforme à `^\w[\w '&-]{1,79}$` (expression `MOT` de `forecastro/pipeline.py`).
- `description` et `reason` : écrites à partir des seules publications de `evidence_ids` ; aucune
  plateforme absente de `sources` n'y est citée (sinon la phrase est retirée, ou remplacée par un
  texte factuel : « X : sujet cité dans N publications récentes »).

## Fichier 6 : `data/output/cycle_lundi.json` (**envoyé à Forecastro le lundi**, ajouté le 01/12/2026)

Format **exact** attendu par `POST /cycle/lundi` :

```json
{"mots": ["cloud cake", "smugar"]}
```

- 1er mot-clé de chaque sujet de `candidates_for_part2.json`, du signal le plus fort au plus faible ;
- sans doublon, avec la **même règle que Forecastro** (`slug` : majuscules, espaces, tirets et accents ignorés) ;
- au plus `LUNDI_MAX_MOTS` = 6 mots (`config.py`) : chaque nouveau mot coûte jusqu'à 0,70 $ de veille
  côté Forecastro (plafond 4,50 $/mois) ;
- recréé à chaque `python analyze.py` et `python enrich.py`.

Envoi : `python lundi.py --reel` (voir README). Sans `--reel`, `lundi.py` ne fait que simuler.

## Ce qui ne change PAS d'un lundi à l'autre

- Si l'analyse tombe en **panne** (LLM indisponible, aucune publication), **aucun** de ces fichiers
  n'est modifié : ce sont ceux de la semaine précédente. `data/output/analyze_report.json` le dit
  (`"statut": "panne"`), et `lundi.py` n'envoie rien.
- Si seul l'enrichissement échoue, les sujets sont valides mais sans `ce_qui_se_dit` / `origine`.

---

## Ce que la Partie 2 doit garder en tête

- Ce sont des **tendances candidates**, pas validées. Une tendance sans courbe Google Trends exploitable est **exclue**.
- Les vues et likes ne prouvent **pas** une croissance : c'est ta courbe qui tranche.
- Si un mot-clé ne donne rien dans Google Trends, essaie les autres de la liste avant d'exclure.
