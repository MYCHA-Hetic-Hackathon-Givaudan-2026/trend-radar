"""
free_sources.py — Sources GRATUITES, sans Apify (appelées par collect.py).

    news_rss : flux RSS de sites culinaires + Google News RSS
    reddit   : flux RSS PUBLICS officiels de quelques subreddits

RGPD : on ne garde JAMAIS le champ auteur. Seulement titre, résumé, lien, date, nom du flux.
Politesse : User-Agent clair (config.HTTP_USER_AGENT), rythme lent, arrêt si le site refuse.
"""
import html
import re
import time

import feedparser
import httpx  # utilise les certificats "certifi" (évite les erreurs SSL sous Windows)

import config

TAG_RE = re.compile(r"<[^>]+>")


def strip_html(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(TAG_RE.sub(" ", s or ""))).strip()


def fetch_feed(url: str) -> tuple[int, list]:
    r = httpx.get(url, headers={"User-Agent": config.HTTP_USER_AGENT},
                  follow_redirects=True, timeout=30)
    if r.status_code != 200:
        return r.status_code, []
    return 200, feedparser.parse(r.content).entries


def entry_to_item(e, feed_name: str) -> dict:
    # ⚠️ volontairement PAS de e.author / e.authors (RGPD)
    return {
        "feed": feed_name,
        "title": strip_html(e.get("title", "")),
        "summary": strip_html(e.get("summary", "")),
        "link": e.get("link"),
        "published": e.get("published") or e.get("updated"),
    }


def collect_news_rss() -> list[dict]:
    items = []
    for name, url in config.NEWS_FEEDS.items():
        try:
            status, entries = fetch_feed(url)
            print(f"    {name:24} HTTP {status}, {len(entries)} articles")
            items += [entry_to_item(e, name) for e in entries]
        except Exception as ex:  # un flux qui plante ne bloque pas les autres
            print(f"    {name:24} ERREUR {ex}")
        time.sleep(1)
    return items


SUBMITTED_BY_RE = re.compile(r"submitted by\s+/?u/\S+.*$", re.IGNORECASE)


def collect_reddit() -> list[dict]:
    """Flux RSS publics officiels (top de la semaine). Si Reddit refuse (403/429),
    on attend UNE fois puis on abandonne : pas de contournement."""
    items = []
    for sub in config.REDDIT_SUBREDDITS:
        url = f"https://www.reddit.com/r/{sub}/top/.rss?t=week&limit=50"
        status, entries = fetch_feed(url)
        if status in (403, 429):
            print(f"    r/{sub:14} HTTP {status} (refusé) → nouvel essai dans 60 s…")
            time.sleep(60)
            status, entries = fetch_feed(url)
        print(f"    r/{sub:14} HTTP {status}, {len(entries)} posts")
        for e in entries:
            it = entry_to_item(e, f"r/{sub}")
            # le résumé Reddit finit par "submitted by /u/pseudo [link] [comments]" → on coupe
            it["summary"] = SUBMITTED_BY_RE.sub("", it["summary"]).strip()
            items.append(it)
        time.sleep(config.REDDIT_DELAY_SECONDS)
    if not items:
        print("    [!] Reddit refuse l'accès anonyme : il faudrait une appli Reddit (OAuth, "
              "compte gratuit) pour collecter légalement. Source vide.")
    return items
