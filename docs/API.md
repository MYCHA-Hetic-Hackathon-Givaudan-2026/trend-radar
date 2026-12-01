# API Forecastro : guide pour l'équipe tech

On donne un mot-clé (aliment ou boisson). L'API répond avec deux choses indépendantes :

- **la prédiction** : buzz ou tendance, à partir de Google Trends seul ;
- **la veille** : ce qui se passe en ce moment sur les réseaux. Elle ne change jamais la prédiction.

Exemple complet, avec de vraies données (veille du 01/12/2026) :
[exemples/banana_bread_latte.json](../exemples/banana_bread_latte.json).
Il suffit pour construire l'interface, sans lancer l'API.

Installation et lancement : voir le [README](../README.md). Une fenêtre Chrome s'ouvre pendant les
calculs (Google Trends). Un clone neuf ne contient aucun résultat : `GET /sujets` est vide.

## Routes

| Route | Rôle | Payant |
|---|---|---|
| `GET /health` | L'API tourne | non |
| `GET /ui/` | Interface de test (lit `/sujets` et `/resultat`) | non |
| `GET /sujets` | Mots suivis (prédiction enregistrée) | non |
| `GET /ecartes` | Mots écartés, avec la raison | non |
| `GET /resultat/{mot_cle}` | Dernier JSON complet ; `404` si jamais prédit ou écarté | non |
| `POST /prediction` | `{"mot_cle", "categorie"?, "refaire"?}` : prédiction seule | non |
| `POST /veille` | `{"mot_cle", "mode"?}` : veille seule ; `404` sans prédiction | oui |
| `POST /forecast` | `{"mot_cle", "categorie"?, "mode"?}` : prédiction si absente, puis veille | oui |
| `POST /cycle/lundi` | `{"mots": [...], "mode"?, "simulation"?}` | oui |
| `POST /cycle/jeudi` | `{"mode"?, "simulation"?}` | oui |
| `GET /forecast/{id}` | Suivi de n'importe quel `POST` | non |

Un `POST` de calcul répond `202` et un `id`. Interroger ensuite `GET /forecast/{id}` :
`statut` vaut `en_cours` (voir `etape`), `termine` (voir `resultat`) ou `erreur` (voir `erreur`).
Un seul calcul à la fois, sinon `409`. Les `id` sont perdus au redémarrage, pas les résultats.

`mode` : `standard` (0,70 $ maximum prévu par mot, par défaut) ou `large` (2 $ maximum).

## Le rythme lundi / jeudi

L'API contient la logique, **le déclenchement (cron) est côté tech** :

- **lundi** : `POST /cycle/lundi` avec la liste des mots de la semaine (des chaînes de caractères) ;
- **jeudi** : `POST /cycle/jeudi`.

| Mot | Lundi | Jeudi |
|---|---|---|
| Nouveau | prédiction, puis veille s'il n'est pas écarté | – |
| Écarté avant, de nouveau dans la liste | nouvel essai | – |
| Déjà suivi, dans la liste ou non | veille | veille |

Une prédiction enregistrée n'est pas refaite. Les majuscules, espaces, tirets et accents sont ignorés
pour reconnaître un mot, mais un pluriel est un autre mot. Une erreur sur un mot n'arrête pas les
autres. Le bilan (`nouveaux`, `actualises`, `ecartes`, `erreurs`) est dans `resultat`.
`"simulation": true` renvoie ce qui serait fait, sans rien lancer.

## Le JSON

| Champ | Sens |
|---|---|
| `sujet`, `categorie` | Mot-clé ; `food` ou `beverage` |
| `detecte_le` | Date de la première prédiction |
| `prediction.label` | `buzz` ou `tendance` |
| `prediction.score` | Positif = buzz, négatif = tendance. **Pas une probabilité.** |
| `prediction.t0` | Mois du décollage |
| `prediction.avertissements` | Présent seulement s'il y en a |
| `veille` | Absent tant qu'aucune veille n'a été faite |
| `veille.dernier_releve`, `veille.nb_releves` | Date du relevé ; nombre de jours de relevé |
| `veille.kpis` | Un bloc par source ; un bloc absent est expliqué dans `manquants` |
| `veille.top_videos` | 10 vidéos les plus vues de moins de 2 ans |
| `manquants` | `[{champ, raison}]` : ce qui n'a pas pu être calculé. Jamais de `null` ni de valeur inventée. |

Dans chaque bloc de `kpis` :

| Champ | Sens |
|---|---|
| `n`, `n_precedent` | Contenus utilisés, période récente et période d'avant (Instagram : `n` = tous les Reels lus) |
| `valeur_avant` | Valeur de la période d'avant |
| `variation` | Pourcentage : `0.125` = +12,5 % |
| `variation_pts` | Points : `27.2` = de 18 % à 45 % |
| `comparaison` | Les deux périodes comparées |
| `attention` | Le piège de lecture, **à afficher à côté du chiffre** |

| Source | KPI | Périodes comparées |
|---|---|---|
| `google_trends` | `variation_3j` ; `region_top` et `regions` (code ISO, intérêt de 0 à 100) | 3 jours / 3 jours d'avant |
| `tiktok` | `vues_nouvelles_videos_7j`, `part_vues_top_video`, `taux_enregistrement` | 7 j / 7 j |
| `instagram` | `reels_populaires_90j`, `part_reels_recents_90j` | 90 j / 90 j |
| `youtube` | `taux_engagement_6m` = (j'aime + commentaires) / vues | 6 mois / 6 mois |
| `youtube_commentaires` | `part_positifs_6m`, `part_negatifs_6m`, `part_intention_6m` (veut tester, acheter ou refaire) | 6 mois / 6 mois |
| `x` | `part_avis` : avis personnels | derniers tweets / semaine précédente |

Les périodes diffèrent selon la source : **ne pas comparer les variations entre sources**. Les deux
périodes sont retéléchargées à chaque relevé et triées par date de publication.

Un sujet écarté renvoie `{"sujet", "ecarte": true, "raison"}`. Raisons : pas de décollage, vague pas
encore confirmée, base déjà haute, saisonnier, marque, aucun volume.

## Limites à connaître

- **Modèle** : AUC 0,97 en leave-one-out, mais sur 45 sujets dont 10 buzz seulement.
- **T0 sensible** : Google recalcule ses valeurs. Pour « banana bread latte », T0 = 2026-01 le 30/11
  et 2025-06 le 01/12 (une valeur passée de 18 à 19, pile sur le seuil). Verdict identique les deux fois.
- **T0 des données** : T0 est le 1er des 3 mois au-dessus du seuil pour 39 sujets d'entraînement ;
  les 6 autres utilisent le 3e mois.
- **Textes classés par un LLM** (Groq, `gpt-oss-20b`, un seul passage) : les chiffres dépendent du modèle.
  Sur 100 commentaires, `gpt-oss-20b` et `gpt-oss-120b` donnent le même sentiment dans 81 % des cas.
- **YouTube** : API officielle (100 recherches par jour, gratuite) ; dates exactes, mais seulement les vidéos les
  mieux classées. Au plus 100 commentaires classés par période, tirés au hasard.
- **Petits échantillons** : les variations de X et des commentaires sont indicatives.
- **TikTok** : la recherche ne rend pas toujours les mêmes vidéos, et les vidéos récentes ont eu moins
  de temps pour faire des vues.
- **Google Trends** : méthode non officielle, blocages (429) possibles. 18 s entre requêtes, 6 min après un blocage.
- **Budget** : l'offre Apify gratuite (5 $/mois) ne tient pas le rythme lundi/jeudi. X y est limité à
  5 lancements par mois, une veille en utilise 2. Au-delà de 4,50 $ par mois, le code refuse les appels
  (`MOIS_MAX` dans `forecastro/sources/apify.py`). Si aucune source ne répond, l'ancienne veille est gardée.
- **Pas d'authentification** : en ajouter une avant d'exposer l'API, les routes payantes utilisent la clé Apify.

## Ce qui a été testé

| Élément | État |
|---|---|
| Prédiction + veille de bout en bout, mode `large` | Réel, 1 sujet (« banana bread latte ») |
| Prédiction seule | Réel, 1 sujet |
| `/veille` et `/cycle/*` via l'API, mode `standard` | Tests automatiques avec fausses sources ; `standard` jamais exécuté en réel |

Tests : `.venv/bin/python -m pytest`
