"""
preprocess.py — Étape 2 : nettoyer et mettre toutes les sources au même format.

Usage :  python preprocess.py
Entrée : data/raw/*_raw.json
Sortie : data/processed/normalized_data.json

RGPD : on ne garde AUCUN pseudo, nom de compte ni photo de profil.
Seulement : texte, date, chiffres, URL (pour la traçabilité).
"""
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import config


# ── Petits outils ─────────────────────────────────────────
def first(item: dict, *keys):
    """Renvoie la première valeur non vide parmi plusieurs noms de champs possibles.
    (Les Actors n'ont pas tous les mêmes noms de champs.)"""
    for k in keys:
        v = item.get(k)
        if v not in (None, "", []):
            return v
    return None


def to_number(v):
    """Convertit en nombre. Valeur manquante → None (et PAS 0)."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, float):
        return v          # ne pas tronquer 521.3 en 521
    try:
        return float(v) if isinstance(v, str) and "." in v else int(v)
    except (TypeError, ValueError):
        return None


def to_date(v):
    """Convertit une date (texte ISO ou timestamp) en texte ISO, ou None."""
    if v is None:
        return None
    try:
        if isinstance(v, (int, float)):
            return datetime.fromtimestamp(v, tz=timezone.utc).isoformat()
        s = str(v).replace("Z", "+00:00")
        try:
            d = datetime.fromisoformat(s)
        except ValueError:
            try:  # format Twitter : "Mon Nov 30 10:00:00 +0000 2026"
                d = datetime.strptime(str(v), "%a %b %d %H:%M:%S %z %Y")
            except ValueError:  # format RSS : "Sat, 28 Nov 2026 12:30:00 GMT"
                d = parsedate_to_datetime(str(v))
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return d.isoformat()
    except (ValueError, TypeError, OSError):
        return None


MENTION_RE = re.compile(r"@\S+")   # tout ce qui suit un @ (pseudos avec point, lettres décoratives…)
REDDIT_USER_RE = re.compile(r"(?<!\w)/?u/[\w-]+", re.IGNORECASE)   # pseudos Reddit (u/pseudo)
URL_RE = re.compile(r"https?://\S+")


def remove_names(text: str, *names) -> str:
    """Efface du texte le nom/pseudo de l'auteur (souvent repris en #hashtag)."""
    for n in {n for n in names if n and len(str(n)) >= 3}:
        text = re.sub(r"#?" + re.escape(str(n)), "", text, flags=re.IGNORECASE)
    return text


def clean_text(text) -> str:
    """Retire les @pseudos (RGPD) et les liens, réduit les espaces, coupe si trop long."""
    if not text:
        return ""
    text = MENTION_RE.sub("@user", str(text))
    text = REDDIT_USER_RE.sub("u/user", text)
    text = URL_RE.sub("", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[: config.MAX_TEXT_LENGTH]


def hashtags_to_text(tags) -> str:
    if not tags:
        return ""
    names = [t.get("name", "") if isinstance(t, dict) else str(t) for t in tags]
    return " ".join("#" + n.lstrip("#") for n in names if n)


# ── Un "traducteur" par source → format commun ────────────
def from_tiktok(it):
    # Champs vérifiés sur une vraie sortie de clockworks/tiktok-scraper (30/11/2026).
    # On ignore volontairement authorMeta, mentions, detailedMentions, locationMeta (RGPD).
    text = it.get("text") or ""
    # n'ajoute que les hashtags absents du texte (évite les doublons)
    extra = [h for h in hashtags_to_text(it.get("hashtags")).split()
             if h.lower() not in text.lower()]
    text = f'{text} {" ".join(extra)}'
    # certains comptes mettent leur propre nom en hashtag (#nomducompte) → on l'efface
    author = it.get("authorMeta") or {}
    text = remove_names(text, author.get("name"), author.get("nickName"))
    # webVideoUrl contient le pseudo (tiktok.com/@pseudo/video/ID) → lien sans pseudo
    vid = it.get("id")
    return {
        "text": text,
        "date": first(it, "createTimeISO", "createTime"),
        "views": it.get("playCount"),
        "likes": it.get("diggCount"),
        "comments": it.get("commentCount"),
        "shares": it.get("shareCount"),
        "url": f"https://m.tiktok.com/v/{vid}.html" if vid else None,
    }


def from_instagram(it):
    # Champs vérifiés sur une vraie sortie de apify/instagram-scraper (30/11/2026).
    # Ignorés (RGPD) : ownerUsername, ownerFullName, ownerId, mentions, firstComment,
    # latestComments, coauthorProducers, locationName.
    caption = it.get("caption") or ""
    extra = [h for h in hashtags_to_text(it.get("hashtags")).split()
             if h.lower() not in caption.lower()]
    text = remove_names(f'{caption} {" ".join(extra)}',
                        it.get("ownerUsername"), it.get("ownerFullName"))
    likes = it.get("likesCount")
    return {
        "text": text,
        "date": it.get("timestamp"),
        "views": first(it, "videoPlayCount", "igPlayCount", "videoViewCount"),
        "likes": likes if isinstance(likes, int) and likes >= 0 else None,  # -1 = likes masqués
        "comments": it.get("commentsCount"),
        "shares": it.get("sharesCount"),
        "url": it.get("url"),   # instagram.com/p/CODE/ : pas de pseudo dedans
    }


def from_twitter(it):
    # Champs vérifiés sur une vraie sortie de apidojo/twitter-scraper-lite (30/11/2026).
    # Ignorés (RGPD) : author, inReplyToUsername, entities (mentions), place.
    author = it.get("author") or {}
    text = remove_names(first(it, "fullText", "text") or "",
                        author.get("userName"), author.get("name"))
    tid = it.get("id")
    return {
        "text": text,
        "date": it.get("createdAt"),
        "views": it.get("viewCount"),
        "likes": it.get("likeCount"),
        "comments": it.get("replyCount"),
        "shares": it.get("retweetCount"),
        # url = x.com/<pseudo>/status/ID → lien officiel sans pseudo
        "url": f"https://x.com/i/status/{tid}" if tid else None,
    }


def from_rss(it):
    # Format produit par free_sources.py (déjà sans champ auteur).
    title, summary = it.get("title") or "", it.get("summary") or ""
    if summary.lower().startswith(title.lower()[:40]):   # Google News répète le titre
        summary = ""
    return {
        "text": f"{title}. {summary}" if summary else title,
        "date": it.get("published"),
        "views": None, "likes": None, "comments": None, "shares": None,
        "url": it.get("link"),
    }


def from_food_trend_radar(it):
    # Champs vérifiés sur une vraie sortie de ekong/food-trend-radar (30/11/2026) :
    # name, growthPct, trendScore, viewsLast7Days, avgDailyViews, wikipediaUrl,
    # dailyViews = [{"date": "AAAA-MM-JJ", "views": n}, ...] (pas de champ date global).
    name = it.get("name")
    growth = it.get("growthPct")
    daily = it.get("dailyViews") or []
    last_day = daily[-1].get("date") if daily and isinstance(daily[-1], dict) else None
    return {
        "text": f"{name} (Wikipedia, croissance {growth} %)" if growth is not None else str(name),
        # date = dernier jour mesuré ; à défaut, la date de collecte
        "date": last_day or datetime.now(timezone.utc).isoformat(),
        "views": it.get("viewsLast7Days"),   # vues Wikipédia sur les 7 derniers jours
        "likes": None, "comments": None, "shares": None,
        "url": it.get("wikipediaUrl"),
        # métriques en plus, propres à cette source
        "growth_pct": to_number(growth),
        "trend_score": to_number(it.get("trendScore")),
        "avg_daily_views": to_number(it.get("avgDailyViews")),
    }


CONVERTERS = {
    "tiktok": from_tiktok,
    "instagram": from_instagram,
    "twitter": from_twitter,
    "food_trend_radar": from_food_trend_radar,
    "news_rss": from_rss,
    "reddit": from_rss,
}


# ── Pipeline de nettoyage ─────────────────────────────────
def fingerprint(text: str) -> str:
    """Empreinte du texte pour repérer les doublons et republications."""
    base = re.sub(r"[^a-z0-9 ]", "", text.lower())
    base = re.sub(r"\s+", " ", base).strip()
    return hashlib.md5(base.encode()).hexdigest()


def main() -> list[dict]:
    limit = datetime.now(timezone.utc) - timedelta(days=config.COLLECTION_WINDOW_DAYS)
    stats = {}
    records, seen = [], set()

    for source, convert in CONVERTERS.items():
        raw_file = config.RAW_DIR / f"{source}_raw.json"
        if not raw_file.exists():
            print(f"[ ] {source} : pas de fichier brut, ignoré.")
            continue

        items = json.loads(raw_file.read_text(encoding="utf-8"))
        kept = too_old = dup = empty = ads = 0

        for it in items:
            if not isinstance(it, dict):
                continue
            if it.get("error"):   # élément d'erreur renvoyé par l'Actor (ex. hashtag vide)
                empty += 1
                continue
            if it.get("isAd") or it.get("isSponsored") or it.get("paidPartnership"):
                # pub / partenariat payé = pas une tendance spontanée
                ads += 1
                continue
            r = convert(it)
            text = clean_text(r["text"])
            if len(text) < 3:
                empty += 1
                continue

            date = to_date(r["date"])
            if date and datetime.fromisoformat(date) < limit:
                too_old += 1
                continue

            fp = fingerprint(text)
            if fp in seen:   # même contenu déjà vu (même sur une autre plateforme)
                dup += 1
                continue
            seen.add(fp)

            rec = {
                "id": len(records) + 1,
                "source": source,
                "text": text,
                "date": date,
                "views": to_number(r["views"]),
                "likes": to_number(r["likes"]),
                "comments": to_number(r["comments"]),
                "shares": to_number(r["shares"]),
                "url": r["url"],
            }
            if source == "food_trend_radar":
                rec["growth_pct"] = r.get("growth_pct")
                rec["trend_score"] = r.get("trend_score")
                rec["avg_daily_views"] = r.get("avg_daily_views")
            records.append(rec)
            kept += 1

        stats[source] = {"brut": len(items), "gardés": kept,
                         "trop_vieux": too_old, "doublons": dup, "vides": empty, "pubs": ads}

    config.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    config.NORMALIZED_FILE.write_text(
        json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\nRésumé du nettoyage :")
    for s, st in stats.items():
        print(f"  {s:18} {st}")
    print(f"\n[✓] {len(records)} publications → {config.NORMALIZED_FILE}")
    return records


if __name__ == "__main__":
    main()
