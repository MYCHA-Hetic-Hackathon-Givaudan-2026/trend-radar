"""KPI de veille. Aucune valeur inventée : ce qui n'est pas calculable lève
NonCalculable (-> liste `manquants` du JSON). Chaque KPI donne son échantillon.

Chaque variation compare deux périodes de même durée, par date de publication ;
la durée dépend du rythme de la source (7 jours à 6 mois).
"""
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

# TikTok : 7 j, car sa recherche ne rend un flux continu que sur ~14 jours.
J_TIKTOK, J_INSTA, J_YOUTUBE, J_COM, J_X = 7, 90, 182, 182, 7
MIN_N = 5  # en dessous, une part n'a pas de sens


# La recherche TikTok ne rend pas les mêmes vidéos d'un appel à l'autre (mesuré le
# 30/11/2026 : une vidéo absente faisait passer la variation de +900 % à -60 %).
# Une variation n'est donc donnée qu'avec assez de vidéos dans les deux périodes.
MIN_VARIATION = 20


class NonCalculable(ValueError):
    pass


# ---------- outils ----------
def _norm(s):
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if c.isalnum())


def pertinent(sujet, *textes):
    """Tous les mots du sujet figurent dans les textes (titre, description, hashtags)."""
    t = _norm(" ".join(x or "" for x in textes))
    return all(_norm(m) in t for m in re.split(r"[\s\-]+", sujet) if m)


def date_de(s):
    d = datetime.fromisoformat(s.replace("Z", "+00:00")) if "T" in s else None
    if d is None:  # format X : « Mon Nov 30 17:20:53 +0000 2026 »
        p = s.split()
        d = parsedate_to_datetime(f"{p[0]}, {p[2]} {p[1]} {p[5]} {p[3]} {p[4]}")
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def periodes(contenus, releve, champ, jours):
    """(les `jours` derniers jours, les `jours` précédents), par date de publication."""
    cur, prec, d = [], [], timedelta(days=jours)
    for c in contenus:
        age = releve - date_de(c[champ])
        if timedelta(0) <= age < d:
            cur.append(c)
        elif d <= age < 2 * d:
            prec.append(c)
    return cur, prec


def _pts(a, b):
    return round(100 * (a - b), 1)


def vues_par_jour(vues, date, releve):
    return round(vues / max((releve - date_de(date)).total_seconds() / 86400, 1))


def _part(videos, calcul, mini=MIN_N):
    if len(videos) < mini:
        raise NonCalculable(f"{len(videos)} contenus, minimum {mini}")
    vues = sum(v["playCount"] for v in videos)
    if vues == 0:
        raise NonCalculable("aucune vue")
    return calcul(videos) / vues


# ---------- TikTok ----------
def tiktok_filtrer(items, sujet):
    return [v for v in items if v.get("createTimeISO") and v.get("playCount") is not None
            and pertinent(sujet, v.get("text"), *[h.get("name") for h in v.get("hashtags") or []])]


def tiktok(items, sujet, releve, limite, manquants):
    cur, prec = periodes(tiktok_filtrer(items, sujet), releve, "createTimeISO", J_TIKTOK)
    if not cur:
        raise NonCalculable(f"aucune vidéo du sujet sur les {J_TIKTOK} derniers jours")
    plafond = len(items) >= limite
    vues, avant = (sum(v["playCount"] for v in p) for p in (cur, prec))
    out = {f"vues_nouvelles_videos_{J_TIKTOK}j": vues, "n": len(cur),
           "n_precedent": len(prec), "plafond_atteint": plafond}
    if plafond:
        manquants.append({"champ": "tiktok.variation",
                          "raison": f"limite de {limite} vidéos atteinte : vues partielles"})
    elif min(len(cur), len(prec)) < MIN_VARIATION or not avant:
        manquants.append({"champ": "tiktok.variation", "raison":
                          f"{len(cur)} et {len(prec)} vidéos par période, minimum {MIN_VARIATION} "
                          "(recherche TikTok instable)"})
    else:
        out["variation"] = round((vues - avant) / avant, 3)
        out["valeur_avant"] = avant
    for bloc, cle, calcul in (
            ("concentration", "part_vues_top_video", lambda p: max(v["playCount"] for v in p)),
            ("enregistrements", "taux_enregistrement",
             lambda p: sum(v.get("collectCount") or 0 for v in p))):
        try:
            b = {cle: round(_part(cur, calcul), 4)}
        except NonCalculable as e:
            manquants.append({"champ": f"tiktok.{bloc}", "raison": str(e)})
            continue
        try:
            a, pr = _part(cur, calcul, MIN_VARIATION), _part(prec, calcul, MIN_VARIATION)
            b.update(variation_pts=round(100 * (a - pr), 2), valeur_avant=round(pr, 4))
        except NonCalculable as e:
            manquants.append({"champ": f"tiktok.{bloc}.variation_pts",
                              "raison": f"{e} par période (recherche TikTok instable)"})
        out[bloc] = b
    return out


# ---------- Instagram ----------
def instagram(items, releve):
    """Renouvellement : Reels mis en avant sur le hashtag, publiés depuis 90 jours vs les
    90 jours d'avant (Instagram ne donne pas la liste des derniers Reels publiés)."""
    r = [x for x in items if x.get("timestamp") and not x.get("error")]
    if len(r) < MIN_N:
        raise NonCalculable(f"{len(r)} Reels datés, minimum {MIN_N}")
    cur, prec = periodes(r, releve, "timestamp", J_INSTA)
    out = {f"reels_populaires_{J_INSTA}j": len(cur), "n_precedent": len(prec), "n": len(r),
           f"part_reels_recents_{J_INSTA}j": round(len(cur) / len(r), 3)}
    if not prec:
        raise NonCalculable("aucun Reel sur la période précédente")
    return {**out, "variation": round((len(cur) - len(prec)) / len(prec), 3),
            "valeur_avant": len(prec)}


# ---------- YouTube ----------
def youtube_filtrer(items, sujet):
    # titre et hashtags seulement : les descriptions sont bourrées de mots-clés
    return [v for v in items if v.get("date") and pertinent(
        sujet, v.get("title"), *(v.get("hashtags") or []))]


def youtube(items, sujet, releve):
    """Engagement : (j'aime + commentaires) / vues des vidéos du sujet, par semestre."""
    def taux(vs):
        if len(vs) < MIN_N:
            raise NonCalculable(f"{len(vs)} vidéos du sujet, minimum {MIN_N}")
        return sum(x["likes"] + x["commentsCount"] for x in vs) / sum(x["viewCount"] for x in vs)
    v = [x for x in youtube_filtrer(items, sujet) if x.get("viewCount")
         and x.get("likes") is not None and x.get("commentsCount") is not None]
    cur, prec = periodes(v, releve, "date", J_YOUTUBE)
    t, avant = taux(cur), taux(prec)
    return {"taux_engagement_6m": round(t, 4), "n": len(cur), "n_precedent": len(prec),
            "variation_pts": round(100 * (t - avant), 2), "valeur_avant": round(avant, 4)}


# ---------- commentaires ----------
_UNITE = {"second": 0, "minute": 0, "hour": 0, "day": 1, "week": 7, "month": 30, "year": 365}


def age_jours(texte):
    """« 5 months ago (edited) » -> 150 ; None si illisible. Précision : le mois."""
    m = re.match(r"(\d+) (second|minute|hour|day|week|month|year)s? ago", texte or "")
    return int(m[1]) * _UNITE[m[2]] if m else None


# ---------- étiquettes LLM ----------
def part(etiquettes, champ, valeur, mini=MIN_N):
    e = [x for x in etiquettes if x]
    if len(e) < mini:
        raise NonCalculable(f"{len(e)} textes classés, minimum {mini}")
    return round(sum(x[champ] == valeur for x in e) / len(e), 3)


# ---------- Google Trends ----------
def trends_variation(journaliere):
    pts = [p for p in journaliere if not p["partiel"]]
    cur, prec = (sum(p["v"] for p in q) / 3 for q in (pts[-3:], pts[-6:-3]))
    if prec == 0:
        raise NonCalculable("intérêt nul sur les 3 jours précédents")
    return {"variation_3j": round((cur - prec) / prec, 3), "interet_moyen_3j": round(cur, 1),
            "valeur_avant": round(prec, 1),
            "comparaison": f"du {pts[-3]['date']} au {pts[-1]['date']}, contre du "
                           f"{pts[-6]['date']} au {pts[-4]['date']}"}


# Comment lire chaque bloc : périodes comparées (d'après la date de publication) et piège.
LECTURE = {
    "tiktok": ("vidéos publiées depuis 7 jours, contre celles publiées 7 à 14 jours avant le relevé",
               "les vues sont celles du jour du relevé : les vidéos plus anciennes ont eu plus de "
               "temps pour en faire, la variation des vues est donc tirée vers le bas. La recherche "
               "TikTok ne rend pas toujours les mêmes vidéos."),
    "instagram": ("Reels publiés depuis 90 jours, contre 90 à 180 jours",
                  "porte sur les Reels qu'Instagram met en avant sur le hashtag, pas sur tous les "
                  "Reels publiés ; un Reel récent a eu moins de temps pour être mis en avant."),
    "youtube": ("vidéos publiées depuis 6 mois, contre 6 à 12 mois",
                "vidéos les mieux classées par YouTube, pas toutes."),
    "youtube_commentaires": ("commentaires de moins de 6 mois, contre 6 à 12 mois",
                             "âge des commentaires connu au mois près ; les deux groupes ne viennent "
                             "pas forcément des mêmes vidéos. Classement fait par un LLM (3 votes)."),
    "x": ("derniers tweets trouvés, contre une recherche sur les 7 à 14 jours avant le relevé",
          "10 tweets au plus par groupe : simple indication. Classement fait par un LLM (3 votes)."),
}
