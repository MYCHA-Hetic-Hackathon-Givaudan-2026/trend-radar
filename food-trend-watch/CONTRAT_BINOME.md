# Contrat entre la Partie 1 (signaux) et la Partie 2 (validation / prédiction)

**Partie 1 (Hakim)** produit les fichiers ci-dessous.
**Partie 2 (binôme)** les lit pour récupérer les courbes Google Trends / YouTube et prédire.

Règle : **le format ne change pas sans prévenir l'autre.** Seul le contenu change.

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

## Fichier 4 : `data/output/watchlist.json` (à surveiller, ajouté le 30/11/2026)

Les tendances vues sur **une seule source** (même après le contre-check Wikipédia).
**Même format exact que `trends.json`**, avec `"status": "watch_single_source"` et `source_count` = 1.

Ce ne sont **pas** des tendances retenues : elles ne respectent pas la règle des 2 sources.
Tu peux les tester dans Google Trends si tu as du temps, mais `trends.json` reste la référence.
Si l'une d'elles réapparaît sur une 2e source lors d'une prochaine collecte, elle passera dans `trends.json`.

---

## Ce que la Partie 2 doit garder en tête

- Ce sont des **tendances candidates**, pas validées. Une tendance sans courbe Google Trends exploitable est **exclue**.
- Les vues et likes ne prouvent **pas** une croissance : c'est ta courbe qui tranche.
- Si un mot-clé ne donne rien dans Google Trends, essaie les autres de la liste avant d'exclure.
