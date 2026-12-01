# Forecastro : buzz ou tendance ?

Givaudan AI Innovation Challenge 2026, thème 3 (groupe 17).

On donne un mot-clé (aliment ou boisson). L'API répond :

1. **Prédiction** : le sujet est-il un **buzz** (il retombe) ou une **tendance** (il dure) ?
   Modèle MiniRocket + Ridge, sur la courbe Google Trends seule.
2. **Veille** : ce qui se passe en ce moment sur Google, TikTok, Instagram, YouTube et X.
   Elle informe, elle ne change jamais la prédiction.

Résultat réel (veille du 01/12/2026) : [exemples/banana_bread_latte.json](exemples/banana_bread_latte.json)

## Comment ça marche

```
mot-clé
   │
   ├─ PRÉDICTION (gratuite, une fois par sujet)
   │    Google Trends mensuel → décollage (T0) et filtres
   │    → courbe hebdo sur 3 ans, fin T0+2 mois → modèle → buzz / tendance
   │
   └─ VEILLE (payante, prévue le lundi et le jeudi)
        Apify + YouTube officiel + Google Trends → KPI par source (textes classés par un LLM)
   │
   ▼
 JSON
```

## Démarrage

Prérequis : Python 3.13 et Google Chrome.

```bash
python3.13 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env          # puis remplir les trois clés
.venv/bin/uvicorn forecastro.api:app --port 8001
```

Interface : http://127.0.0.1:8001/ui/. Swagger : http://127.0.0.1:8001/docs. Pour y afficher l'exemple sans rien lancer de payant :

```bash
mkdir -p donnees_locales/sorties
cp exemples/banana_bread_latte.json donnees_locales/sorties/
```

Tests (sans clé ni réseau) : `.venv/bin/python -m pytest`

## Structure

| Chemin | Contenu |
|---|---|
| `forecastro/api.py` | Les routes FastAPI |
| `forecastro/pipeline.py` | Un sujet : prédire, veiller, assembler le JSON |
| `forecastro/cycle.py` | Tous les sujets : logique du lundi et du jeudi |
| `forecastro/prediction/` | `t0.py` (décollage, filtres), `modele.py` (entraînement, prédiction) |
| `forecastro/veille/` | `collecte.py` (appels aux sources), `kpis.py` (calculs) |
| `forecastro/sources/` | Accès externes : `trends.py`, `youtube.py` (API officielle), `apify.py` (avec plafonds de coût), `llm.py` |
| `forecastro/web/` | Interface de test : globe, carte et fiche du sujet |
| `data/entrainement/` | Les 45 sujets étiquetés et leurs courbes |
| `models/` | Modèle entraîné et rapport |
| `exemples/` | JSON de sortie réel |
| `tests/` | Tests automatiques |
| `donnees_locales/` | Créé à l'usage : résultats, caches, données brutes (hors git) |

## Résultats du modèle

45 sujets (10 buzz, 35 tendances), en leave-one-out : **AUC 0,969**, 10 buzz sur 10 retrouvés,
3 tendances classées buzz. Encourageant, mais 10 buzz restent peu.
Pour refaire la vérification : `.venv/bin/python -m forecastro.prediction.modele`

## Documentation

- [docs/API.md](docs/API.md) : routes, champs du JSON, limites, ce qui a été testé
- [docs/pipeline.md](docs/pipeline.md) : méthode du modèle
- [docs/critere.md](docs/critere.md) : choix des sujets et règle T0

La première version du projet (Wikipédia) reste sur la branche `main`.
