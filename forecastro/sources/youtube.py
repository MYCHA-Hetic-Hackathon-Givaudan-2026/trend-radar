"""API officielle YouTube (Data API v3, gratuite) : vidéos et commentaires datés.

Quota par jour : 100 recherches, 10 000 unités pour le reste (1 par page). Les
noms d'auteurs ne sont pas conservés.
"""
import os
from datetime import datetime, timedelta, timezone

import requests
from dotenv import load_dotenv

from forecastro.chemins import RACINE

load_dotenv(RACINE / ".env")
API = "https://www.googleapis.com/youtube/v3/"
PAGES = 2  # de 50 résultats, par recherche


class YoutubeErreur(RuntimeError):
    pass


def _get(chemin, **params):
    cle = os.environ.get("YOUTUBE_API_KEY")
    if not cle:
        raise YoutubeErreur("YOUTUBE_API_KEY absente du .env")
    r = requests.get(API + chemin, params=params, headers={"X-goog-api-key": cle}, timeout=30)
    if r.status_code != 200:
        raisons = [e.get("reason") for e in
                   (r.json().get("error", {}).get("errors") or [{}])] if r.text else []
        raise YoutubeErreur(f"YouTube HTTP {r.status_code} {raisons}")
    return r.json()


def chercher(sujet, debut, fin, ordre="relevance", pages=PAGES):
    """Vidéos publiées entre deux dates, les mieux classées par YouTube."""
    iso = lambda d: d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    ids, jeton = [], {}
    for _ in range(pages):
        d = _get("search", part="snippet", q=sujet, type="video", order=ordre, maxResults=50,
                 publishedAfter=iso(debut), publishedBefore=iso(fin), **jeton)
        ids += [i["id"]["videoId"] for i in d["items"]]
        if not d.get("nextPageToken"):
            break
        jeton = {"pageToken": d["nextPageToken"]}
    ids = list(dict.fromkeys(ids))
    out = []
    for k in range(0, len(ids), 50):
        for v in _get("videos", part="snippet,statistics",
                      id=",".join(ids[k:k + 50]))["items"]:
            s = v["statistics"]
            out.append({"id": v["id"], "url": f"https://www.youtube.com/watch?v={v['id']}",
                        "title": v["snippet"]["title"], "date": v["snippet"]["publishedAt"],
                        "chaine": v["snippet"]["channelId"],
                        # absents quand la chaîne les masque
                        **{k2: int(s[k1]) for k1, k2 in (("viewCount", "vues"), ("likeCount", "likes"),
                                                         ("commentCount", "commentaires")) if k1 in s}})
    return out


def commentaires(video, depuis, pages=3):
    """Commentaires publiés depuis `depuis`, du plus récent au plus ancien, sans ceux de
    la chaîne elle-même. Commentaires désactivés -> liste vide."""
    out, jeton = [], {}
    for _ in range(pages):
        try:
            d = _get("commentThreads", part="snippet", videoId=video["id"], maxResults=100,
                     order="time", textFormat="plainText", **jeton)
        except YoutubeErreur as e:
            if "commentsDisabled" in str(e) or "videoNotFound" in str(e):
                return out
            raise
        for i in d["items"]:
            c = i["snippet"]["topLevelComment"]["snippet"]
            if datetime.fromisoformat(c["publishedAt"].replace("Z", "+00:00")) < depuis:
                return out
            if c.get("authorChannelId", {}).get("value") != video["chaine"]:
                out.append({"video": video["id"], "date": c["publishedAt"], "texte": c["textDisplay"]})
        if not d.get("nextPageToken"):
            break
        jeton = {"pageToken": d["nextPageToken"]}
    return out


def collecter(sujet, maintenant, pertinent, j_videos, j_com):
    """Vidéos du sujet et commentaires, sur la période récente et la précédente."""
    j = lambda n: maintenant - timedelta(days=n)
    toutes = {}
    for debut, fin in ((j(2 * j_videos), j(j_videos)), (j(j_videos), maintenant)):
        for v in chercher(sujet, debut, fin):
            if pertinent(sujet, v["title"]):
                toutes[v["id"]] = v
    com = [c for v in toutes.values() if v.get("commentaires")
           for c in commentaires(v, j(2 * j_com))]
    return {"videos": list(toutes.values()), "commentaires": com}
