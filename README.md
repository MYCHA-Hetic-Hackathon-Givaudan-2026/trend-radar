# Trend Radar : repérer, prédire et suivre les sujets food et boisson

Givaudan AI Innovation Challenge 2026, thème 3 (groupe 17).

1. **Repérer** (`food-trend-watch/`) : les mots nouveaux vus sur les réseaux et dans la presse.
2. **Prédire** (`forecastro/`) : **buzz** (il retombe) ou **tendance** (il dure) ? Modèle MiniRocket +
   Ridge, sur la courbe Google Trends seule.
3. **Suivre** (`forecastro/`) : la veille sur Google, TikTok, Instagram, YouTube et X. Elle informe,
   elle ne change jamais la prédiction.

Résultats réels : [banana bread latte](exemples/banana_bread_latte.json) (tendance),
[dot cake](exemples/dot_cake.json) (buzz),
[blanket dumplings](exemples/blanket_dumplings.json) (tendance, de justesse).

## Comment ça marche

```
LUNDI   food-trend-watch/lundi.py
          collecte → nettoyage → LLM + vérifications → cycle_lundi.json {"mots": [...]}
                     │
                     ▼  POST /cycle/lundi
        forecastro (API)
          mot nouveau    → prédiction (gratuite, une fois) → veille (payante)
          mot déjà suivi → veille
JEUDI   POST /cycle/jeudi → veille de tous les mots suivis

ÉCRAN   GET /sujets, GET /resultat/{mot_cle}, interface /ui/
```

Il y a **une seule API** (Forecastro). La détection est un script, à lancer une fois par semaine.

## Démarrage

Prérequis : Python 3.13 et Google Chrome.

```bash
python3.13 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env          # puis remplir les clés (communes aux deux parties)
.venv/bin/uvicorn forecastro.api:app --port 8001
```

Interface : http://127.0.0.1:8001/ui/. Swagger : http://127.0.0.1:8001/docs. Pour y afficher les
exemples sans rien lancer de payant :

```bash
mkdir -p donnees_locales/sorties
cp exemples/*.json donnees_locales/sorties/
```

## Lundi et jeudi

```bash
.venv/bin/python food-trend-watch/lundi.py          # SIMULATION : ne lance et n'envoie rien
.venv/bin/python food-trend-watch/lundi.py --reel   # pour de vrai (payant : Apify)
curl -X POST localhost:8001/cycle/jeudi -H 'content-type: application/json' -d '{}'   # payant
```

Le déclenchement automatique est à programmer (heures à choisir), par exemple avec cron, l'API étant lancée :

```
0 6 * * 1  cd /chemin/du/depot && .venv/bin/python food-trend-watch/lundi.py --reel
0 6 * * 4  curl -s -X POST localhost:8001/cycle/jeudi -H 'content-type: application/json' -d '{}'
```

Sans frais : `{"mots": ["cloud cake"], "simulation": true}` sur `POST /cycle/lundi`.

**Un cycle complet n'a jamais tourné en réel**, faute de budget : il est testé hors ligne et en simulation.

## Tests (sans clé ni réseau)

```bash
.venv/bin/python -m pytest
```

## Structure

| Chemin | Contenu |
|---|---|
| `food-trend-watch/` | Détection des mots ; `lundi.py` enchaîne tout ; [guide](food-trend-watch/README.md), [contrat](food-trend-watch/CONTRAT_BINOME.md) |
| `forecastro/api.py` | Les routes FastAPI |
| `forecastro/pipeline.py` | Un sujet : prédire, veiller, assembler le JSON |
| `forecastro/cycle.py` | Tous les sujets : logique du lundi et du jeudi |
| `forecastro/prediction/` | `t0.py` (décollage, filtres), `modele.py` (entraînement, prédiction) |
| `forecastro/veille/` | `collecte.py` (appels aux sources), `kpis.py` (calculs) |
| `forecastro/sources/` | `trends.py`, `youtube.py` (API officielle), `apify.py` (avec plafonds de coût), `llm.py` |
| `forecastro/web/` | Interface de test : globe, carte et fiche du sujet |
| `data/entrainement/`, `models/` | Les 45 sujets étiquetés, le modèle et son rapport |
| `exemples/` | JSON de sortie réels |
| `tests/`, `food-trend-watch/tests/` | Tests automatiques |
| `donnees_locales/` | Créé à l'usage : résultats, caches, données brutes (hors git) |

## Résultats du modèle

45 sujets (10 buzz, 35 tendances), en leave-one-out : **AUC 0,969**, 10 buzz sur 10 retrouvés,
3 tendances classées buzz. Encourageant, mais 10 buzz restent peu.
Pour refaire la vérification : `.venv/bin/python -m forecastro.prediction.modele`

## Documentation

- [docs/API.md](docs/API.md) : routes, champs du JSON, limites, ce qui a été testé
- [docs/pipeline.md](docs/pipeline.md) : méthode du modèle
- [docs/critere.md](docs/critere.md) : choix des sujets et règle T0

La première version du projet (Wikipédia) est conservée sur la branche
[archive-v1-wikipedia](https://github.com/malickl/GROUPE-17-TrendRadar/tree/archive-v1-wikipedia).
