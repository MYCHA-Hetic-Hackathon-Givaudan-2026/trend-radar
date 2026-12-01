"""Collecte de la veille : appels aux sources, KPI, vidéos les plus vues."""
import json
import traceback
from datetime import timedelta

from forecastro.chemins import DOSSIER
from forecastro.sources import apify, llm
from forecastro.sources.trends import TrendsIndisponible
from forecastro.veille import kpis

RELEVES = DOSSIER / "releves"
# Volumes par mode : TikTok, Instagram, YouTube (par type), vidéos commentées,
# commentaires par vidéo, tweets par période.
VOLUMES = {"standard": dict(tiktok=60, insta=15, yt=8, com_videos=4, com=18, x=10),
           "large": dict(tiktok=100, insta=60, yt=40, com_videos=10, com=20, x=10)}
MIN_COM = 10
PRIX = {"tiktok": 0.0063, "insta": 0.0027, "yt": 0.004, "com": 0.002, "x": 0.002}
ERREURS = (apify.ActorEchec, apify.BudgetDepasse, kpis.NonCalculable, llm.LLMEchec,
           TrendsIndisponible)

COMMENTAIRES = {
    "sentiment": {"positif": "likes the topic, the recipe or the drink/food itself",
                  "negatif": "dislikes or criticises it", "neutre": "neither, question or off-topic"},
    "intention": {"oui": "wants to try, make or buy it, or asks for the recipe, ingredients "
                         "or where to get it", "non": "no such intent"}}
TWEETS = {"nature": {"avis": "personal opinion or experience (tried it, likes, dislikes, craving)",
                     "actualite": "news, launch, promotion or shop announcement",
                     "autre": "anything else, or not about the topic"}}


def relever(sujet, gt, manquants, log, mode="standard"):
    N = VOLUMES[mode]
    R = apify.Releve(sujet, large=mode == "large")
    blocs, videos = {}, []

    def essai(champ, f):
        log(champ)
        try:
            blocs[champ] = f()
        except ERREURS as e:
            manquants.append({"champ": champ, "raison": str(e)})
        except Exception as e:  # réseau, format inattendu : une source ne bloque pas les autres
            traceback.print_exc()
            manquants.append({"champ": champ, "raison": f"erreur {type(e).__name__}"})

    def noter(plateforme, url, vues, quand, t):
        if t - kpis.date_de(quand) > timedelta(days=730):
            return  # top_videos : 2 dernières années seulement
        videos.append({"plateforme": plateforme, "url": url, "vues": vues,
                       "publiee_le": quand[:10],
                       "vues_par_jour": kpis.vues_par_jour(vues, quand, t)})

    def f_tiktok():
        it, t = R.lancer("tiktok_mois", "clockworks/tiktok-scraper",
                         {"searchQueries": [sujet], "resultsPerPage": N["tiktok"],
                          "searchSection": "/video", "videoSearchSorting": "LATEST",
                          "videoSearchDateFilter": "PAST_MONTH"},
                         N["tiktok"] * PRIX["tiktok"] + 0.001, 0.5)
        for v in kpis.tiktok_filtrer(it, sujet):
            noter("tiktok", v["webVideoUrl"], v["playCount"], v["createTimeISO"], t)
        return kpis.tiktok(it, sujet, t, N["tiktok"], manquants)

    def f_insta():
        it, t = R.lancer("instagram", "apify/instagram-scraper",
                         {"directUrls": ["https://www.instagram.com/explore/tags/"
                                         f"{kpis._norm(sujet)}/"],
                          "resultsType": "reels", "resultsLimit": N["insta"]},
                         N["insta"] * PRIX["insta"])
        for v in it:
            if v.get("videoPlayCount") and v.get("timestamp") and not v.get("error"):
                noter("instagram", v["url"], v["videoPlayCount"], v["timestamp"], t)
        return kpis.instagram(it, t)

    def yt():
        return R.lancer("youtube_tout", "streamers/youtube-scraper",
                        {"searchQueries": [sujet], "maxResults": N["yt"],
                         "maxResultsShorts": N["yt"]}, 2 * N["yt"] * PRIX["yt"])

    def f_youtube():
        it, t = yt()
        for v in kpis.youtube_filtrer(it, sujet):
            if v.get("viewCount") is not None:
                noter("youtube", v["url"], v["viewCount"], v["date"], t)
        return kpis.youtube(it, sujet, t)

    def f_com():
        it, t = yt()
        # vidéos de moins de 2 ans les plus commentées
        ok = [v for v in kpis.youtube_filtrer(it, sujet)
              if t - kpis.date_de(v["date"]) < timedelta(days=730)]
        top = sorted(ok, key=lambda v: -(v.get("commentsCount") or 0))[:N["com_videos"]]
        if not top:
            raise kpis.NonCalculable("aucune vidéo du sujet trouvée")
        com, _ = R.lancer("youtube_commentaires", "streamers/youtube-comments-scraper",
                          {"startUrls": [{"url": v["url"]} for v in top], "maxComments": N["com"],
                           "sortCommentsBy": "NEWEST_FIRST"},
                          len(top) * N["com"] * PRIX["com"], 0.5)
        com = [c for c in com if c.get("comment")]
        e = llm.etiqueter([c["comment"] for c in com], sujet, COMMENTAIRES)
        ages = [kpis.age_jours(c.get("publishedTimeText")) for c in com]
        cur = [x for x, a in zip(e, ages) if a is not None and a < kpis.J_COM]
        prec = [x for x, a in zip(e, ages) if a is not None and kpis.J_COM <= a < 365]
        out = {"n": sum(x is not None for x in cur), "n_precedent": sum(x is not None for x in prec)}
        for nom, champ, val in (("positifs", "sentiment", "positif"),
                                ("negatifs", "sentiment", "negatif"),
                                ("intention", "intention", "oui")):
            p = kpis.part(cur, champ, val, MIN_COM)
            out[f"part_{nom}_6m"] = p
            try:
                avant = kpis.part(prec, champ, val, MIN_COM)
                out[f"variation_pts_{nom}"] = kpis._pts(p, avant)
                out[f"valeur_avant_{nom}"] = avant
            except kpis.NonCalculable as err:
                manquants.append({"champ": f"youtube_commentaires.variation_pts_{nom}",
                                  "raison": f"période précédente : {err}"})
        return out

    def f_x():
        # deux périodes de 7 jours, une recherche chacune
        def avis(source, extra):
            it, _ = R.lancer(source, "apidojo/twitter-scraper-lite",
                             {"searchTerms": [f'"{sujet}"'], "sort": "Latest",
                              "maxItems": N["x"], **extra}, N["x"] * PRIX["x"], 0.05)
            t = [k["text"] for k in it if k.get("text") and kpis.pertinent(sujet, k["text"])]
            e = llm.etiqueter(t, sujet, TWEETS)
            return kpis.part(e, "nature", "avis"), sum(x is not None for x in e)
        auj = R.horodatage.date()
        p, n = avis("x", {})
        out = {"part_avis": p, "n": n}
        try:
            avant, n2 = avis("x_precedent", {
                "start": (auj - timedelta(days=2 * kpis.J_X)).isoformat(),
                "end": (auj - timedelta(days=kpis.J_X)).isoformat()})
            out.update(n_precedent=n2, variation_pts=kpis._pts(p, avant), valeur_avant=avant)
        except ERREURS as e:
            manquants.append({"champ": "x.variation_pts", "raison": str(e)})
        return out

    essai("tiktok", f_tiktok)
    essai("instagram", f_insta)
    essai("youtube", f_youtube)
    essai("youtube_commentaires", f_com)
    essai("x", f_x)
    g = {}
    try:
        g.update(kpis.trends_variation(gt["jour"]))
    except kpis.NonCalculable as e:
        manquants.append({"champ": "google_trends.variation_3j", "raison": str(e)})
    if gt["regions"]:
        g["region_top"] = {k: gt["regions"][0][k] for k in ("region", "iso")}
        g["regions"] = gt["regions"]
    else:
        manquants.append({"champ": "google_trends.regions", "raison": "aucune région renvoyée"})
    blocs["google_trends"] = g
    for champ, (comparaison, attention) in kpis.LECTURE.items():
        if champ in blocs:
            blocs[champ].update(comparaison=comparaison, attention=attention)

    jour = R.horodatage.date().isoformat()
    dossier = RELEVES / apify.slug(sujet)
    dossier.mkdir(parents=True, exist_ok=True)
    nb = sum(f.stem < jour for f in dossier.glob("*.json")) + 1
    par_url = {v["url"]: v for v in sorted(videos, key=lambda v: v["vues"])}
    top = sorted(par_url.values(), key=lambda v: -v["vues"])[:10]
    if set(blocs) - {"google_trends"}:
        (dossier / f"{jour}.json").write_text(json.dumps(
            {"date": jour, "kpis": blocs, "vues": {u: v["vues"] for u, v in par_url.items()}},
            ensure_ascii=False))
    try:
        cout = R.actualiser() if R.runs else 0.0
    except Exception:  # le coût n'est qu'informatif ici
        cout = R.depense
    return {"dernier_releve": jour, "nb_releves": nb, "kpis": blocs, "top_videos": top}, cout
