"""
config.py — Tous les réglages du pipeline au même endroit.
Pour changer un mot-clé, un budget ou un seuil : c'est ICI, pas dans le code.
"""
import os
import re
from pathlib import Path

# ── Dossiers ──────────────────────────────────────────────
DATA_DIR = Path("data")
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
OUTPUT_DIR = DATA_DIR / "output"

NORMALIZED_FILE = PROCESSED_DIR / "normalized_data.json"
LLM_PROPOSALS_FILE = PROCESSED_DIR / "llm_proposals.json"  # réponses brutes du LLM (analyze --reuse-llm)
TRENDS_FILE = OUTPUT_DIR / "trends.json"
KEYWORDS_FILE = OUTPUT_DIR / "google_trends_keywords.json"
REJECTED_FILE = OUTPUT_DIR / "trends_rejected.json"   # tendances écartées (transparence)
WATCHLIST_FILE = OUTPUT_DIR / "watchlist.json"        # tendances vues sur 1 seule source
CANDIDATES_FILE = OUTPUT_DIR / "candidates_for_part2.json"  # trends + watchlist (lu par la Partie 2)
CYCLE_LUNDI_FILE = OUTPUT_DIR / "cycle_lundi.json"    # {"mots": [...]} envoyé à Forecastro le lundi
REPORT_FILE = OUTPUT_DIR / "analyze_report.json"      # rapport de la dernière analyse (lots, panne…)
COSTS_FILE = RAW_DIR / "costs.json"                   # coût de la DERNIÈRE collecte de chaque source
RUNS_JOURNAL_FILE = RAW_DIR / "apify_runs.jsonl"      # journal : 1 ligne par exécution Apify (même échouée)
ARCHIVE_DIR = RAW_DIR / "archive"                     # données brutes des semaines précédentes

# ── Clés (.env) ───────────────────────────────────────────
# Par défaut on lit le ".env" de la RACINE du dépôt (commun avec forecastro/), ou à défaut un
# ".env" resté dans ce dossier. Si la variable d'environnement FTW_ENV_FILE est définie, on lit
# le fichier qu'elle indique (ex. un .env gardé ailleurs, jamais copié).
def load_env() -> None:
    from dotenv import load_dotenv
    here = Path(__file__).resolve().parent
    path = os.environ.get("FTW_ENV_FILE")
    if not path:
        path = next((p for p in (here.parent / ".env", here / ".env") if p.exists()), None)
    if path:
        load_dotenv(path)

# ── Budget ────────────────────────────────────────────────
MAX_CHARGE_PER_ACTOR_USD = 0.25   # plafond par scraper et par exécution
# Plafond MENSUEL pour les collectes Apify de CE projet (journal RUNS_JOURNAL_FILE, mois civil UTC).
# Une semaine réelle coûte ≈ 0,62 $ (30/11/2026) → ≈ 2,50 $ pour 4 lundis.
# ⚠️ Si le compte Apify est partagé avec Forecastro (plafond 4,50 $/mois de son côté), l'offre
# gratuite (5 $/mois) ne suffit pas aux deux : à vérifier avec l'équipe.
MONTHLY_BUDGET_USD = 3.00

# ── Règles de sélection ───────────────────────────────────
COLLECTION_WINDOW_DAYS = 14  # on ne garde que les 14 derniers jours
MIN_SOURCES = 2              # une tendance doit apparaître sur au moins 2 sources
MAX_TRENDS = 20              # le LLM renvoie au maximum 20 tendances

# Filtre « nouveauté » (demande de la Partie 2 : seule une NOUVELLE vague Google Trends compte,
# au-dessus du niveau des 3 années précédentes). Le LLM classe chaque sujet ; ces listes sont
# un filet de sécurité en Python, appliqué au nom et aux mots-clés de la tendance.
# Termes saisonniers : exclus s'ils apparaissent comme mot dans le nom ou un mot-clé.
SEASONAL_TERMS = ["thanksgiving", "christmas", "xmas", "noël", "noel", "halloween", "easter",
                  "pâques", "valentine", "holiday", "festive", "pumpkin", "peppermint",
                  "gingerbread", "eggnog", "candy cane", "mulled wine"]
# Termes installés depuis longtemps : exclus si le nom ou un mot-clé est EXACTEMENT l'un d'eux
# (« strawberry matcha » n'est donc pas exclu par cette liste, seul « matcha » l'est).
ESTABLISHED_TERMS = ["tiramisu", "matcha", "hot chocolate", "sourdough"]
# Marques et enseignes : un sujet qui en contient une (nom ou mots-clés, pas la description) est écarté
# (« marque + produit », édition limitée d'une enseigne). Mot entier, sans tenir compte des
# majuscules ; tirets et apostrophes typographiques ramenés à « - » et « ' » avant comparaison.
BRAND_TERMS = [
    # boissons
    "red bull", "coca-cola", "coca cola", "coke", "pepsi", "monster energy",
    "prime hydration", "alani", "alani nu", "nello", "nello energy", "ghost energy", "c4 energy",
    "mogu mogu", "starbucks", "dunkin", "dutch bros", "tim hortons", "costa coffee",
    # snacks et confiserie
    "fritos", "doritos", "cheetos", "lay's", "pringles", "takis", "oreo", "kitkat", "kit kat",
    "cadbury", "hershey", "m&m's", "skittles", "nutella", "goofy's candy company",
    # licences de films
    "home alone",
    # enseignes et chaînes
    "mcdonald's", "mcdonalds", "burger king", "kfc", "taco bell", "wendy's", "chipotle",
    "panda express", "cheesecake factory", "krispy kreme", "chick-fil-a", "domino's",
    "pizza hut", "popeyes", "sam's club", "costco", "trader joe's", "walmart", "ikea",
]
# Volontairement absents (mots courants) : « target », « celsius », « subway », « prime ».

# Mot-clé envoyé à Google Trends / Forecastro (le 1er de google_trends_keywords).
# Doit respecter l'expression MOT de Forecastro (forecastro/pipeline.py) : ^\w[\w '&-]{1,79}$
KEYWORD_RE = re.compile(r"^\w[\w '&-]{1,79}$")
KEYWORD_MAX_WORDS = 4

# Signal minimal pour entrer dans candidates_for_part2.json (sinon : watchlist.json seulement)
CANDIDATE_MIN_SOURCES = 2    # source_count >= 2 …
CANDIDATE_MIN_MENTIONS = 2   # … OU mention_count >= 2

# ── Lundi (envoi à Forecastro, lundi.py) ──────────────────
FORECASTRO_URL_DEFAULT = "http://127.0.0.1:8001"   # remplaçable par FORECASTRO_URL dans .env
LUNDI_MAX_MOTS = 6           # Forecastro : veille ≤ 0,70 $/nouveau mot, plafond 4,50 $/mois
LUNDI_POLL_SECONDS = 30      # intervalle de suivi de GET /forecast/{id}
LUNDI_POLL_MAX_HOURS = 12    # au-delà, lundi.py arrête de suivre (le calcul continue côté API)

# Contre-check Wikipédia (API Wikimedia Pageviews, gratuite) pour les tendances à 1 source
WIKI_RECENT_DAYS = 14        # vues des 14 derniers jours…
WIKI_BASELINE_DAYS = 28      # …comparées aux 4 semaines d'avant
WIKI_MIN_GROWTH_PCT = 10     # +10 % minimum → source "wikipedia_check"

# Identité envoyée aux sites gratuits (RSS, Reddit, Wikipédia) : claire, sans donnée perso
HTTP_USER_AGENT = "food-trend-watch/0.2 (student research project, non-commercial)"
MAX_TEXT_LENGTH = 500        # on coupe les textes trop longs (moins cher pour le LLM)

# ── LLM ───────────────────────────────────────────────────
LLM_MODEL = "openai/gpt-oss-120b"
LLM_TEMPERATURE = 0.1
LLM_MAX_TOKENS = 2500            # réponse max par lot
# Groq gratuit : 8 000 tokens/minute (entrée + sortie) → analyse par lots + pause
LLM_BATCH_INPUT_TOKENS = 3800    # taille d'un lot de publications (estimation)
LLM_TEXT_CHARS = 180             # texte envoyé au LLM par publication (le reste est gardé en local)
LLM_MAX_PER_BATCH = 15           # candidates max gardées par lot (nouvelles + quelques exclues)
LLM_MERGE_MAX_TOKENS = 3500      # réponse max de l'étape de fusion
LLM_PAUSE_SECONDS = 62           # pause entre deux appels (limite par minute)
KEYWORD_MATCH_MIN_CHARS = 4      # mots-clés plus courts ignorés pour la recherche Python
LLM_MAX_ATTEMPTS = 4             # échecs successifs d'un appel avant de déclarer une PANNE
LLM_RETRY_SECONDS = 65           # attente entre deux essais d'un même appel
GROUND_INPUT_TOKENS = 2500       # description/reason : publications envoyées pour UN sujet
GROUND_MAX_TOKENS = 1200         # réponse max (description + reason + réflexion du modèle)
GROUND_TOKENS_PER_MINUTE = 7500  # marge sous la limite de 8 000 tokens/minute

# enrich.py (résumés "ce_qui_se_dit") — même modèle, même limite Groq gratuite
ENRICH_INPUT_TOKENS = 3000       # taille max des publications envoyées pour UNE tendance
ENRICH_MAX_TOKENS = 1500         # réponse max (2 phrases + réflexion du modèle)
ENRICH_REASONING = "medium"      # lecture plus attentive (évite de mélanger les sujets)
ENRICH_TOKENS_PER_MINUTE = 7500  # marge sous la limite de 8 000 tokens/minute

# ── Sources (Actors Apify) ────────────────────────────────
# Paramètres vérifiés le 30/11/2026 sur l'input schema de chaque Actor (API Apify).
# Prix vérifiés le même jour (forfait gratuit Apify) — voir le commentaire de chaque source.
# L'ordre compte : Food Trend Radar d'abord (source la plus sûre, sans données perso).
ACTORS = {
    "food_trend_radar": {
        # Prix : 0,005 $ au démarrage + 0,01 $ par tendance renvoyée.
        # 18 découvertes + 6 watchlist (toujours incluses) = 24 max → ≤ 0,245 $
        "actor_id": "ekong/food-trend-radar",
        "input": {
            "discover": True,
            "useDefaultWatchlist": True,
            # produits repérés dans les collectes précédentes (noms de pages Wikipédia vérifiés)
            "watchlist": ["Hibiscus tea", "Buldak", "Limeade", "Hot chocolate",
                          "Guava", "Tanghulu"],
            "maxResults": 18,
            "minGrowthPct": 10,
            "minDailyViews": 150,
        },
    },
    "tiktok": {
        # Prix : 0,0037 $/vidéo + 0,0013 $/vidéo (filtre de date) = 0,005 $/vidéo
        # 8 recherches × 10 vidéos = 80 vidéos → ≈ 0,40 $
        "actor_id": "clockworks/tiktok-scraper",
        "input": {
            "searchQueries": ["new drink", "drink trend", "viral snack", "trending dessert",
                              "new food product", "food trend 2026", "functional drink",
                              "viral recipe"],
            "resultsPerPage": 10,
            "searchSection": "/video",
            # pas de filtre "14 jours" chez TikTok : "PAST_WEEK" est le plus proche sans
            # payer des vidéos plus vieilles qu'on jetterait ensuite
            "videoSearchDateFilter": "PAST_WEEK",
            "shouldDownloadVideos": False,
        },
        # Cet Actor refuse de démarrer sous 0,50 $ de plafond (minimum imposé par Apify).
        "max_charge_usd": 0.50,
    },
    "twitter": {
        # Prix : 0,016 $/recherche (≈40 premiers tweets inclus) + 0,0008 $/tweet (6-10 recherches)
        # 6 recherches + 100 tweets max → ≈ 0,18 $
        "actor_id": "apidojo/twitter-scraper-lite",
        "input": {
            "searchTerms": [
                '"new drink" OR "drink trend" lang:en -filter:replies',
                '"viral snack" OR "new snack" lang:en -filter:replies',
                '"trending dessert" OR "viral dessert" lang:en -filter:replies',
                '"new food product" OR "food trend 2026" lang:en -filter:replies',
                '"functional drink" OR "functional beverage" lang:en -filter:replies',
                '"viral recipe" OR "tiktok recipe" lang:en -filter:replies',
            ],
            "sort": "Top",
            "maxItems": 100,
            "includeSearchTerms": True,
        },
        # le filtre "since:" (COLLECTION_WINDOW_DAYS) est ajouté automatiquement dans collect.py
        "add_since_filter": True,
    },
    "instagram": {
        # Prix : 0,0027 $ par publication. 6 hashtags × 12 = 72 max → ≈ 0,19 $
        "actor_id": "apify/instagram-scraper",
        "input": {
            "directUrls": [
                "https://www.instagram.com/explore/tags/newdrink/",
                "https://www.instagram.com/explore/tags/drinktrend/",
                "https://www.instagram.com/explore/tags/viralsnack/",
                "https://www.instagram.com/explore/tags/trendingdessert/",
                "https://www.instagram.com/explore/tags/functionaldrink/",
                "https://www.instagram.com/explore/tags/viralrecipe/",
            ],
            "resultsType": "posts",
            "resultsLimit": 12,
            "onlyPostsNewerThan": "14 days",
            "addParentData": False,
        },
    },
}

# ── Sources GRATUITES (sans Apify) ────────────────────────
# Food & Wine et Serious Eats n'ont plus de flux RSS public (404/403 le 30/11/2026) :
# on passe par Google News limité à leur site.
def _gnews(q: str) -> str:
    from urllib.parse import quote_plus
    return (f"https://news.google.com/rss/search?q={quote_plus(q)}+when:{COLLECTION_WINDOW_DAYS}d"
            "&hl=en-US&gl=US&ceid=US:en")

NEWS_FEEDS = {
    "eater": "https://www.eater.com/rss/index.xml",
    "bonappetit": "https://www.bonappetit.com/feed/rss",
    "foodandwine": _gnews("site:foodandwine.com"),
    "seriouseats": _gnews("site:seriouseats.com"),
    "gnews_food_trend": _gnews('"food trend"'),
    "gnews_viral_drink": _gnews('"viral drink"'),
    "gnews_new_food_product": _gnews('"new food product"'),
}

# Reddit : flux RSS PUBLICS officiels uniquement (pas de compte, pas de contournement).
REDDIT_SUBREDDITS = ["food", "tea", "Coffee", "snackexchange", "Baking"]
REDDIT_DELAY_SECONDS = 8   # rythme lent et poli entre deux requêtes
