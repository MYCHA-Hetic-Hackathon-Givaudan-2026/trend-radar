"""Collecte de la veille : appels aux sources, KPI, vidéos les plus vues."""
import json
import random
import traceback
from datetime import datetime, timedelta, timezone

from forecastro.chemins import DOSSIER
from forecastro.sources import apify, llm, youtube
from forecastro.sources.trends import TrendsIndisponible
from forecastro.veille import kpis

RELEVES = DOSSIER / "releves"
# Volumes Apify par mode : vidéos TikTok, Reels, tweets par période. YouTube passe par
# l'API officielle, gratuite.
VOLUMES = {"standard": dict(tiktok=60, insta=15, x=10),
           "large": dict(tiktok=100, insta=60, x=10)}
MAX_COM = 100  # commentaires classés par période (tirage à graine fixe au-delà)
MIN_COM = 10
PRIX = {"tiktok": 0.0063, "insta": 0.0027, "x": 0.002}
ERREURS = (apify.ActorEchec, apify.BudgetDepasse, kpis.NonCalculable, llm.LLMEchec,
           TrendsIndisponible, youtube.YoutubeErreur)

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
        f = R.dossier / "youtube_api.json"
        if not f.exists():
            d = youtube.collecter(sujet, datetime.now(timezone.utc), kpis.pertinent,
                                  kpis.J_YOUTUBE, kpis.J_COM)
            R.dossier.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps({"releve": datetime.now(timezone.utc).isoformat(), **d},
                                    ensure_ascii=False))
        d = json.loads(f.read_text())
        return d, datetime.fromisoformat(d["releve"])

    def f_youtube():
        d, t = yt()
        for v in d["videos"]:
            if "vues" in v:
                noter("youtube", v["url"], v["vues"], v["date"], t)
        return kpis.youtube(d, t, manquants)

    def f_com():
        d, t = yt()
        groupes = kpis.periodes(d["commentaires"], t, "date", kpis.J_COM)
        groupes = [g if len(g) <= MAX_COM else random.Random(0).sample(g, MAX_COM) for g in groupes]
        e = llm.etiqueter([c["texte"] for g in groupes for c in g], sujet, COMMENTAIRES)
        cur, prec = e[:len(groupes[0])], e[len(groupes[0]):]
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
