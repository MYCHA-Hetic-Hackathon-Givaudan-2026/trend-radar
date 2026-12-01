# Food Trend Watch — Partie 1 : détection des signaux

Repère les aliments et boissons **nouveaux ou en émergence** qui ressortent sur plusieurs sources, puis produit les fichiers lus par la Partie 2 (validation Google Trends / YouTube et prédiction, Forecastro).

```
Food Trend Radar (Wikipédia) ┐
TikTok                       │
Instagram                    ├─ collect.py ─→ data/raw/   (+ data/raw/costs.json)
Twitter / X                  │        ↓
Presse (RSS, gratuit)        │  preprocess.py ─→ data/processed/normalized_data.json
Reddit (RSS, gratuit)        ┘        ↓
                               analyze.py (LLM par lots + filtre « nouveauté »
                                           + vérification Python + contre-check Wikipédia)
                                      ↓
                 data/output/trends.json      (nouveaux, ≥ 2 sources)
                 data/output/watchlist.json   (nouveaux, 1 seule source)
                 data/output/trends_rejected.json (écartés + exclusion_reason)
                                      ↓
                               enrich.py : + "ce_qui_se_dit" et "origine"
                                      ↓
                 data/output/candidates_for_part2.json  ─→ Partie 2 (signal ≥ 2 sources ou ≥ 2 mentions)
                 data/output/cycle_lundi.json  {"mots": [...]}  ─→ lundi.py ─→ POST /cycle/lundi (Forecastro)
```

## 0. Chaque lundi (en résumé)

```bash
python lundi.py          # SIMULATION : montre ce qui serait fait, ne lance et n'envoie RIEN
python lundi.py --reel   # pour de vrai : collecte de la semaine (payant, Apify) + analyse
                         # + enrichissement, puis envoi des mots à Forecastro et suivi du calcul
```

- `lundi.py --reel` lance `python main.py --weekly` : les données brutes de la semaine passée sont
  archivées dans `data/raw/archive/AAAA-MM-JJ/` (hors git), puis **toutes** les sources sont recollectées.
  Une source en échec n'a pas de fichier brut cette semaine-là (l'ancien n'est jamais repris).
- Puis `POST {FORECASTRO_URL}/cycle/lundi` avec le contenu de `data/output/cycle_lundi.json`
  (au plus 6 mots), et suivi de `GET /forecast/{id}` jusqu'à `termine` ou `erreur`.
- **Rien n'est envoyé** si l'analyse est en panne ou si la liste de mots est vide.
  Un `409` (calcul déjà en cours côté Forecastro) est affiché, sans nouvel essai.
- `FORECASTRO_URL` se met dans `.env` (défaut `http://127.0.0.1:8001`).
- Clés gardées dans un autre dossier : définir `FTW_ENV_FILE` (chemin du `.env`, rien n'est copié).
  PowerShell, une fois : `setx FTW_ENV_FILE "C:\chemin\vers\.env"` puis rouvrir le terminal.

Codes de sortie de `lundi.py` : 0 ok · 2 analyse en panne · 4 Forecastro occupé (409) · 5 envoi refusé
· 6 calcul Forecastro en erreur · 7 suivi abandonné.

**Derniers résultats : voir [`RESULTATS.md`](RESULTATS.md)** (01/12/2026 : 1 sujet nouveau sur 2 sources, 19 sur 1 source, 16 écartés ; 0,978 $ dépensés).

**Filtre « nouveauté » (01/12/2026)** : la Partie 2 ne garde un sujet que s'il montre une NOUVELLE vague sur Google Trends (au-dessus des 3 années précédentes). Le LLM classe donc chaque sujet (nouveau / installé / saisonnier / marque / générique) et un filet de sécurité Python (`SEASONAL_TERMS`, `ESTABLISHED_TERMS`, `BRAND_TERMS` dans `config.py`) écarte les fêtes, saisons, termes installés et **marques** (y compris « marque + produit » et éditions limitées). Un sujet dont le 1er mot-clé ne respecte pas la règle de Forecastro est écarté aussi. Les sujets écartés restent visibles dans `trends_rejected.json` avec `exclusion_reason`.

## 1. Installation (une fois)

Depuis la **racine du dépôt** (installation et clés communes avec Forecastro) :

```bash
pip install -r requirements.txt
```

Copier `.env.example` en `.env` à la racine, puis coller les clés (sans guillemets) :
- Apify : https://console.apify.com/account/integrations → **« Jetons d'API personnels »**, cliquer sur le jeton pour le copier (il commence par `apify_api_`, ce n'est PAS l'« Identifiant utilisateur »)
- Groq : https://console.groq.com/keys

⚠️ `.env` n'est **jamais** mis sur GitHub (il est dans `.gitignore`).

## 2. Lancer, étape par étape (conseillé)

```bash
python collect.py food_trend_radar   # 1. tester UNE source d'abord
python collect.py                     # 2. puis les autres (celles déjà faites sont sautées)
python preprocess.py                  # 3. nettoyer
python analyze.py                     # 4. LLM + vérification → trends.json (~7 min)
```

Ou tout d'un coup : `python main.py` (collecte + nettoyage + analyse + enrichissement)
Chaque semaine : `python main.py --weekly` (archive les données brutes puis recollecte tout)
Relancer seulement l'analyse (gratuit côté Apify) : `python main.py --no-collect`

**En cas de panne du LLM** (Groq indisponible après plusieurs essais) : `analyze.py` et `main.py`
s'arrêtent avec le code **2**, sans toucher à `data/output/` (les fichiers sont toujours écrits dans un
fichier temporaire puis renommés). `data/output/analyze_report.json` indique la panne, et combien de
lots ont échoué quand la panne n'est que partielle. Si seul `enrich.py` échoue, les sujets restent
valides, sans `ce_qui_se_dit` / `origine`.

**Tests hors ligne** (aucun appel Apify, Groq, Wikipédia ni Forecastro ; le réseau est bloqué pendant les tests) :
`python -m unittest discover -s tests -v`
Refaire seulement la vérification Python, sans rappeler le LLM (résultats stables, quelques secondes) : `python analyze.py --reuse-llm`
(les propositions du LLM sont sauvegardées dans `data/processed/llm_proposals.json` ; valable tant que `normalized_data.json` n'a pas changé)

### Enrichissement pour la maquette Forecastro (optionnel, gratuit)

```bash
python enrich.py                           # ajoute "ce_qui_se_dit" et "origine" (~5-10 min)
python enrich.py --redo "Dubai Chocolate"  # refaire le résumé d'UNE tendance
python enrich.py --all                     # refaire tous les résumés
```

- **Ne relance ni la collecte, ni la détection** : il ajoute seulement 2 champs aux tendances déjà présentes dans `trends.json` et `watchlist.json`.
- `ce_qui_se_dit` : 2 phrases max écrites par le LLM (Groq) à partir des **seules** publications de `evidence_ids`. Garde-fous : aucun `@pseudo`, aucun nom de personne (contrôlé par un 2e appel au LLM), aucun pays absent des textes ; sinon « Pas assez d'informations ».
- `origine` : langues détectées (langdetect) + pays/régions **écrits** dans les textes (dictionnaire Python dans `enrich.py`, jamais deviné).
- Sécurité : copie dans `data/output/*_backup.json` avant d'écrire, puis vérification Python (même nombre de tendances, champs existants identiques, nouveaux champs présents, pas de pseudo, régions bien présentes dans les textes). **Si une vérification échoue, les sauvegardes sont restaurées.**
- Par défaut, les résumés déjà écrits sont gardés (le LLM ne répond pas toujours pareil) mais re-contrôlés.

## 3. Sources

| Source | Outil | Prix (forfait gratuit Apify, vérifié le 30/11/2026) | Plafond |
|---|---|---|---|
| `food_trend_radar` | `ekong/food-trend-radar` (vues Wikipédia) | 0,005 $/lancement + 0,01 $/tendance | 0,25 $ |
| `tiktok` | `clockworks/tiktok-scraper` | 0,005 $/vidéo (filtre de date inclus) | 0,50 $ (minimum imposé par Apify) |
| `twitter` | `apidojo/twitter-scraper-lite` | 0,016 $/recherche + 0,0008 $/tweet | 0,25 $ |
| `instagram` | `apify/instagram-scraper` | 0,0027 $/publication | 0,25 $ |
| `news_rss` | `free_sources.py` (Eater, Bon Appétit, Food & Wine, Serious Eats, Google News) | gratuit | — |
| `reddit` | `free_sources.py` (flux RSS publics officiels) | gratuit | — |

## 4. Règles du pipeline

| Règle | Où la changer |
|---|---|
| Budget max 0,25 $ par source (TikTok 0,50 $) | `config.py` → `MAX_CHARGE_PER_ACTOR_USD`, `"max_charge_usd"` |
| **Budget Apify MENSUEL de ce projet : 3,00 $** (mois civil UTC) | `MONTHLY_BUDGET_USD` |
| Marques et enseignes écartées | `BRAND_TERMS` |
| Signal minimal pour `candidates_for_part2.json` : ≥ 2 sources ou ≥ 2 mentions | `CANDIDATE_MIN_SOURCES`, `CANDIDATE_MIN_MENTIONS` |
| 1er mot-clé : 1 à 4 mots, règle `MOT` de Forecastro | `KEYWORD_RE`, `KEYWORD_MAX_WORDS` |
| Mots envoyés à Forecastro le lundi : 6 max | `LUNDI_MAX_MOTS` |
| 14 derniers jours seulement | `COLLECTION_WINDOW_DAYS` |
| Au moins 2 sources par tendance | `MIN_SOURCES` |
| 20 tendances max | `MAX_TRENDS` |
| Contre-check Wikipédia : +10 % (14 j vs 4 semaines) | `WIKI_MIN_GROWTH_PCT`, `WIKI_RECENT_DAYS`, `WIKI_BASELINE_DAYS` |
| Mots-clés, hashtags, watchlist, flux RSS, subreddits | `ACTORS`, `NEWS_FEEDS`, `REDDIT_SUBREDDITS` |
| Limite Groq gratuite (taille des lots, pause) | `LLM_BATCH_INPUT_TOKENS`, `LLM_PAUSE_SECONDS` |

**Sécurité budget :**
- une source déjà collectée n'est pas relancée (sauf `--force`, ou le lundi avec `--weekly` qui archive d'abord) ;
- **chaque exécution Apify de ce projet**, même échouée, est notée dans le journal local
  `data/raw/apify_runs.jsonl` (date, source, run_id, statut, coût) ;
- avant chaque collecte, `collect.py` additionne les exécutions **du mois en cours** de ce journal
  (coûts relus sur Apify quand c'est possible) et **saute** la source si son plafond ferait dépasser
  `MONTHLY_BUDGET_USD`. Le compteur repart à zéro chaque mois ;
- `data/raw/costs.json` garde seulement le coût de la **dernière** collecte de chaque source.
- ⚠️ Les exécutions faites avant le 01/12/2026 ne sont pas dans le journal (0,978 $ en novembre).
  Si le compte Apify est partagé avec Forecastro (4,50 $/mois de son côté), l'offre gratuite (5 $/mois)
  ne suffit pas aux deux : à vérifier avec l'équipe.

**Anti-hallucination :** le LLM propose, Python vérifie. Les preuves citées doivent exister ; Python recherche aussi les mots-clés de chaque tendance dans **toutes** les publications ; sources et mentions sont recalculées.

**Règle des 2 sources + contre-check Wikipédia :** une tendance vue sur 1 seule source gagne la source `wikipedia_check` si sa page Wikipédia anglaise a ≥ +10 % de vues (API officielle Wikimedia Pageviews). Pas appliqué si la seule source est déjà Food Trend Radar (même signal). Les tendances restées à 1 source vont dans `watchlist.json`.

**RGPD :** pseudos (`@...`, `u/...`), noms d'auteurs (même repris en hashtag) supprimés au nettoyage ; liens TikTok et X réécrits sans pseudo ; champs auteur jamais gardés ; publicités et partenariats payés écartés. Les données brutes ne vont pas sur GitHub.

## 5. Limites (à dire honnêtement)

- **Saisonnalité** : fin novembre, Pumpkin Pie, Hot Chocolate, Peppermint Bark montent chaque année → la Partie 2 doit comparer aux années précédentes.
- **Reddit** bloque l'accès anonyme (403/429) : il faudrait une appli Reddit (compte gratuit, OAuth). Non contourné.
- **Twitter** : peu de résultats (1 recherche sur 6 a répondu).
- **Groq gratuit** limité à 8 000 tokens/minute → analyse en lots (~7 min). Le LLM n'est pas déterministe : les résultats varient un peu d'une exécution à l'autre.
- TikTok, Instagram et X interdisent le scraping dans leurs CGU : collecte **limitée, ponctuelle**, pour un POC de recherche ; Food Trend Radar (Wikipédia) et la presse (RSS) sont les sources les plus sûres.
- Popularité ≠ croissance : le LLM trouve des **candidats**, la Partie 2 valide.

## 6. Répartition

- **Partie 1 (ce dépôt)** : collecte → nettoyage → LLM → `trends.json` (+ `watchlist.json`)
- **Partie 2 (binôme)** : Google Trends / YouTube → validation → prédiction
- Format d'échange : voir **`CONTRAT_BINOME.md`**
