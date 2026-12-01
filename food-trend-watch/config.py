"""
config.py — Tous les réglages du pipeline au même endroit.
Pour changer un mot-clé, un budget ou un seuil : c'est ICI, pas dans le code.
"""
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
COSTS_FILE = RAW_DIR / "costs.json"                   # coût réel de chaque collecte Apify

# ── Budget ────────────────────────────────────────────────
MAX_CHARGE_PER_ACTOR_USD = 0.25   # plafond par scraper et par exécution
TOTAL_BUDGET_USD = 1.50           # plafond pour TOUT le projet (toutes collectes Apify confondues)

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
