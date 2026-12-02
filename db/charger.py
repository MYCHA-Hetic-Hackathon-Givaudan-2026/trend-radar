"""Charge les données de Forecastro dans PostgreSQL (schéma : db/schema.sql).

    python db/charger.py                         # donnees_locales/ du dépôt -> DATABASE_URL
    python db/charger.py --dossier CHEMIN        # autre dossier de données de l'API
    python db/charger.py --ancien FICHIER.json   # ajoute une veille passée (JSON de GET /resultat)
    python db/charger.py --vider                 # vide les tables avant de charger

Ne fait AUCUN appel externe : les classements du LLM ne sont repris que s'ils sont en cache.
Rien n'est inventé : une donnée introuvable est simplement absente, et signalée à la fin.
"""
import argparse
import hashlib
import json
import os
import random
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv  # noqa: E402

from forecastro.chemins import DOSSIER, RACINE  # noqa: E402
from forecastro.prediction.t0 import fin_de_mois  # noqa: E402
from forecastro.sources import apify, llm  # noqa: E402
from forecastro.veille import collecte, kpis as K  # noqa: E402

load_dotenv(RACINE / ".env")
SORTIES_DETECTION = RACINE / "food-trend-watch" / "data" / "output"
signalements = []


def signaler(texte):
    signalements.append(texte)


# --------------------------------------------------------------------------------------
# Outils
# --------------------------------------------------------------------------------------
def anonymiser(texte):
    """Retire les @pseudos ; les textes vides deviennent NULL."""
    t = re.sub(r"@[\w.]+", "@…", texte or "").strip()
    return t or None


def date_x(s):
    """Date d'un tweet : « Thu Nov 26 22:07:42 +0000 2026 »."""
    return datetime.strptime(s, "%a %b %d %H:%M:%S %z %Y").isoformat()


def jour(iso):
    return iso[:10] if iso else None


def empreinte(*parts):
    return hashlib.sha1("|".join(str(p) for p in parts).encode()).hexdigest()[:16]


def lire_json(f):
    return json.loads(Path(f).read_text(encoding="utf-8"))


# Correspondance JSON de l'API -> table kpis. Chaque entrée : (bloc, chemin du chiffre,
# code de l'indicateur, champs de comparaison).
KPI = [
    ("google_trends", "interet_moyen_3j", "google_trends.interet_moyen_3j",
     {"valeur_avant": "valeur_avant", "variation": "variation_3j"}),
    ("tiktok", "vues_nouvelles_videos_7j", "tiktok.vues_nouvelles_videos_7j",
     {"valeur_avant": "valeur_avant", "variation": "variation"}),
    ("tiktok", "concentration.part_vues_top_video", "tiktok.part_vues_top_video",
     {"valeur_avant": "concentration.valeur_avant", "variation_pts": "concentration.variation_pts"}),
    ("tiktok", "enregistrements.taux_enregistrement", "tiktok.taux_enregistrement",
     {"valeur_avant": "enregistrements.valeur_avant", "variation_pts": "enregistrements.variation_pts"}),
    ("instagram", "reels_populaires_90j", "instagram.reels_populaires_90j",
     {"valeur_avant": "valeur_avant", "variation": "variation"}),
    ("instagram", "part_reels_recents_90j", "instagram.part_reels_recents_90j", {}),
    ("youtube", "taux_engagement_6m", "youtube.taux_engagement_6m",
     {"valeur_avant": "valeur_avant", "variation_pts": "variation_pts"}),
    ("youtube_commentaires", "part_positifs_6m", "youtube_commentaires.part_positifs_6m",
     {"valeur_avant": "valeur_avant_positifs", "variation_pts": "variation_pts_positifs"}),
    ("youtube_commentaires", "part_negatifs_6m", "youtube_commentaires.part_negatifs_6m",
     {"valeur_avant": "valeur_avant_negatifs", "variation_pts": "variation_pts_negatifs"}),
    ("youtube_commentaires", "part_intention_6m", "youtube_commentaires.part_intention_6m",
     {"valeur_avant": "valeur_avant_intention", "variation_pts": "variation_pts_intention"}),
    ("x", "part_avis", "x.part_avis", {"valeur_avant": "valeur_avant", "variation_pts": "variation_pts"}),
]
CHAMPS_CONNUS = {"n", "n_precedent", "comparaison", "attention", "plafond_atteint", "region_top",
                 "regions", "valeur_avant", "variation", "variation_3j", "variation_pts", "concentration",
                 "enregistrements"} | {c for _, c, _, _ in KPI} | {
                     f"{p}_{s}" for p in ("valeur_avant", "variation_pts") for s in ("positifs", "negatifs", "intention")}


def chemin(bloc, ch):
    for k in ch.split("."):
        if not isinstance(bloc, dict) or k not in bloc:
            return None
        bloc = bloc[k]
    return bloc


# --------------------------------------------------------------------------------------
# Chargement
# --------------------------------------------------------------------------------------
class Chargeur:
    def __init__(self, cur, dossier):
        self.c, self.dossier = cur, Path(dossier)
        self.contenus = {}  # (sujet_id, plateforme, id_externe) -> id

    def un(self, sql, params=()):
        return self.c.execute(sql, params).fetchone()

    # ---- sujets, prédictions, veilles -------------------------------------------------
    def sujet(self, d):
        cle = apify.slug(d["sujet"])
        r = self.un("SELECT id FROM sujets WHERE cle = %s", (cle,))
        if r:
            return r[0]
        return self.un("INSERT INTO sujets (mot, cle, categorie, detecte_le) VALUES (%s,%s,%s,%s) RETURNING id",
                       (d["sujet"], cle, d["categorie"], d["detecte_le"]))[0]

    def prediction(self, sid, d):
        p = d["prediction"]
        t0 = date.fromisoformat(p["t0"] + "-01")
        existe = self.un("SELECT id FROM predictions WHERE sujet_id=%s AND active AND t0=%s AND score=%s",
                         (sid, t0, p["score"]))
        if existe:
            return existe[0]
        self.c.execute("UPDATE predictions SET active = false WHERE sujet_id = %s", (sid,))
        return self.un("INSERT INTO predictions (sujet_id, calcule_le, label, score, t0, fin_fenetre, avertissements) "
                       "VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                       (sid, d["detecte_le"] + "T00:00:00+00:00", p["label"], p["score"], t0,
                        fin_de_mois(p["t0"], 2), p.get("avertissements", [])))[0]

    def veille(self, sid, d):
        v = d.get("veille")
        if not v:
            return None
        jour_v = v["dernier_releve"]
        brut = self.dossier_brut(d["sujet"], jour_v)
        mode = "large" if brut and brut.name.endswith("_large") else "standard"
        cout = None
        if brut and (brut / "runs.json").exists():
            cout = round(sum(r["cout"] for r in lire_json(brut / "runs.json")), 4)
        if self.un("SELECT 1 FROM veilles WHERE sujet_id=%s AND releve_le=%s AND mode=%s", (sid, jour_v, mode)):
            signaler(f"{d['sujet']} {jour_v} : veille déjà en base, ignorée")
            return None
        vid = self.un("INSERT INTO veilles (sujet_id, releve_le, mode, cout_apify_usd, resultat) "
                      "VALUES (%s,%s,%s,%s,%s) RETURNING id",
                      (sid, jour_v, mode, cout, json.dumps(d, ensure_ascii=False)))[0]
        self.kpis(vid, d)
        self.regions(vid, v["kpis"].get("google_trends", {}))
        for m in d.get("manquants", []):
            self.c.execute("INSERT INTO manquants VALUES (%s,%s,%s) ON CONFLICT DO NOTHING", (vid, m["champ"], m["raison"]))
        if brut:
            self.bruts(sid, vid, d["sujet"], brut)
        else:
            signaler(f"{d['sujet']} {jour_v} : données brutes introuvables, contenus non chargés")
        self.top_videos(sid, vid, v.get("top_videos", []), jour_v)
        return vid

    def dossier_brut(self, mot, jour_v):
        base = self.dossier / "brut" / apify.slug(mot)
        for nom in (jour_v + "_large", jour_v):
            if (base / nom).is_dir():
                return base / nom
        return None

    def kpis(self, vid, d):
        k = d["veille"]["kpis"]
        for bloc, champ, code, comp in KPI:
            b = k.get(bloc)
            val = chemin(b, champ) if b else None
            if val is None:
                continue
            ligne = {c: chemin(b, src) for c, src in comp.items()}
            n, np_ = (b.get("n"), b.get("n_precedent"))
            self.c.execute(
                "INSERT INTO kpis (veille_id, indicateur, valeur, valeur_avant, variation, variation_pts, "
                "n, n_precedent, comparaison, attention) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (vid, code, val, ligne.get("valeur_avant"), ligne.get("variation"), ligne.get("variation_pts"),
                 n, np_, b.get("comparaison"), b.get("attention")))
        for bloc, b in k.items():
            for c in b if isinstance(b, dict) else []:
                if c not in CHAMPS_CONNUS:
                    signaler(f"{d['sujet']} : champ {bloc}.{c} sans colonne (gardé dans veilles.resultat)")

    def regions(self, vid, g):
        periode = "12 mois" if "12 mois" in (g.get("attention") or "") else "3 mois"
        for i, r in enumerate(g.get("regions", []), 1):
            self.c.execute("INSERT INTO regions VALUES (%s,%s,%s,%s,%s,%s)",
                           (vid, r["iso"], r["region"], r["interet"], i, periode))

    # ---- contenus ----------------------------------------------------------------------
    def contenu(self, sid, plateforme, type_, id_ext, veille_jour, parent=None, **champs):
        cle = (sid, plateforme, str(id_ext))
        if cle not in self.contenus:
            r = self.un("INSERT INTO contenus (sujet_id, plateforme, type, id_externe, parent_id, url, titre, texte, "
                        "langue, publie_le, duree_s, premiere_collecte) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                        "ON CONFLICT (sujet_id, plateforme, id_externe) DO UPDATE SET id_externe = EXCLUDED.id_externe "
                        "RETURNING id",
                        (sid, plateforme, type_, str(id_ext), parent, champs.get("url"), champs.get("titre"),
                         anonymiser(champs.get("texte")), champs.get("langue"), champs.get("publie_le"),
                         champs.get("duree_s"), veille_jour))
            self.contenus[cle] = r[0]
        return self.contenus[cle]

    def mesure(self, cid, vid, **m):
        if not any(v is not None for v in m.values()):
            return
        self.c.execute("INSERT INTO mesures VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                       (cid, vid, m.get("vues"), m.get("likes"), m.get("commentaires"), m.get("partages"),
                        m.get("enregistrements")))

    def bruts(self, sid, vid, mot, brut):
        jour_v = brut.name[:10]
        f = brut / "tiktok_mois.json"
        if f.exists():
            for v in lire_json(f)["items"]:
                if not v.get("id") or v.get("isAd"):
                    continue
                cid = self.contenu(sid, "tiktok", "video", v["id"], jour_v, url=f"https://m.tiktok.com/v/{v['id']}.html",
                                   texte=v.get("text"), langue=v.get("textLanguage"), publie_le=v.get("createTimeISO"),
                                   duree_s=(v.get("videoMeta") or {}).get("duration"))
                self.mesure(cid, vid, vues=v.get("playCount"), likes=v.get("diggCount"),
                            commentaires=v.get("commentCount"), partages=v.get("shareCount"),
                            enregistrements=v.get("collectCount"))
        f = brut / "instagram.json"
        if f.exists():
            for v in lire_json(f)["items"]:
                if v.get("error") or not v.get("shortCode"):
                    continue
                lk = v.get("likesCount")
                cid = self.contenu(sid, "instagram", "reel", v["shortCode"], jour_v,
                                   url=f"https://www.instagram.com/p/{v['shortCode']}/", texte=v.get("caption"),
                                   publie_le=v.get("timestamp"), duree_s=int(v["videoDuration"]) if v.get("videoDuration") else None)
                self.mesure(cid, vid, vues=v.get("videoPlayCount"), likes=lk if isinstance(lk, int) and lk >= 0 else None,
                            commentaires=v.get("commentsCount"), partages=v.get("sharesCount"))
        tweets = {}
        for nom in ("x", "x_precedent"):
            f = brut / f"{nom}.json"
            if not f.exists():
                continue
            for t in lire_json(f)["items"]:
                if not t.get("id") or not t.get("text"):  # le mode démo d'Apify renvoie des lignes vides
                    continue
                cid = self.contenu(sid, "x", "tweet", t["id"], jour_v, url=f"https://x.com/i/status/{t['id']}",
                                   texte=t.get("fullText") or t.get("text"), langue=t.get("lang"),
                                   publie_le=date_x(t["createdAt"]) if t.get("createdAt") else None)
                self.mesure(cid, vid, vues=t.get("viewCount"), likes=t.get("likeCount"), commentaires=t.get("replyCount"),
                            partages=t.get("retweetCount"), enregistrements=t.get("bookmarkCount"))
                tweets.setdefault(nom, []).append((t["text"], cid))
        f = brut / "youtube_api.json"
        videos = {}
        if f.exists():
            y = lire_json(f)
            for v in y["videos"]:
                cid = self.contenu(sid, "youtube", "video", v["id"], jour_v, url=v.get("url"), titre=v.get("title"),
                                   publie_le=v.get("date"))
                videos[v["id"]] = cid
                self.mesure(cid, vid, vues=v.get("vues"), likes=v.get("likes"), commentaires=v.get("commentaires"))
            coms = {}
            for c in y["commentaires"]:
                parent = videos.get(c["video"])
                if not parent:
                    continue
                coms[empreinte(c["video"], c["date"], c["texte"])] = self.contenu(
                    sid, "youtube", "commentaire", empreinte(c["video"], c["date"], c["texte"]), jour_v,
                    parent=parent, texte=c["texte"], publie_le=c["date"])
            self.etiquettes_commentaires(vid, mot, y, coms)
        elif any((brut / n).exists() for n in ("youtube_tout.json", "youtube.json")):
            signaler(f"{mot} {jour_v} : vidéos YouTube collectées par l'ancien collecteur Apify, non chargées")
        self.etiquettes_tweets(vid, mot, tweets)
        if (brut / "runs.json").exists():
            for r in lire_json(brut / "runs.json"):
                src = brut / f"{r['source']}.json"
                d = lire_json(src) if src.exists() else {}
                self.c.execute("INSERT INTO collectes (run_id, veille_id, source, acteur, cout_usd, nb_resultats, lance_le) "
                               "VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (run_id) DO NOTHING",
                               (r["id"], vid, r["source"], d.get("actor", "?"), r["cout"],
                                len(d["items"]) if "items" in d else None, d.get("releve") or jour_v + "T00:00:00+00:00"))

    # ---- classements du LLM : relus dans le cache, jamais recalculés ------------------
    def etiqueter_cache(self, textes, mot, champs):
        try:
            return llm.etiqueter(textes, mot, champs)
        except llm.LLMEchec:
            return None

    def etiquettes_commentaires(self, vid, mot, y, coms):
        t = datetime.fromisoformat(y["releve"])
        groupes = K.periodes(y["commentaires"], t, "date", K.J_COM)
        groupes = [g if len(g) <= collecte.MAX_COM else random.Random(0).sample(g, collecte.MAX_COM) for g in groupes]
        tires = [c for g in groupes for c in g]
        e = self.etiqueter_cache([c["texte"] for c in tires], mot, collecte.COMMENTAIRES)
        if e is None:
            signaler(f"{mot} : classements des commentaires absents du cache, non chargés")
            return
        for c, lab in zip(tires, e):
            cid = coms.get(empreinte(c["video"], c["date"], c["texte"]))
            if lab and cid:
                for tache in ("sentiment", "intention"):
                    self.c.execute("INSERT INTO etiquettes VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                                   (cid, vid, tache, lab[tache], llm.MODELE))

    def etiquettes_tweets(self, vid, mot, tweets):
        for nom, liste in tweets.items():
            gardes = [(txt, cid) for txt, cid in liste if K.pertinent(mot, txt)]
            e = self.etiqueter_cache([txt for txt, _ in gardes], mot, collecte.TWEETS) if gardes else []
            if e is None:
                signaler(f"{mot} : classements des tweets ({nom}) absents du cache, non chargés")
                continue
            for (_, cid), lab in zip(gardes, e):
                if lab:
                    self.c.execute("INSERT INTO etiquettes VALUES (%s,%s,'nature',%s,%s) ON CONFLICT DO NOTHING",
                                   (cid, vid, lab["nature"], llm.MODELE))

    def top_videos(self, sid, vid, top, jour_v):
        plat = {"tiktok": "video", "instagram": "reel", "youtube": "video"}
        for rang, o in enumerate(top, 1):
            p, url = o["plateforme"], o["url"]
            m = (re.search(r"/video/(\d+)", url) or re.search(r"/p/([\w-]+)", url) or re.search(r"[?&]v=([\w-]+)", url)
                 or re.search(r"/shorts/([\w-]+)", url))
            ident = m.group(1) if m else url
            cid = self.contenu(sid, p, plat.get(p, "video"), ident, jour_v,
                               url=f"https://m.tiktok.com/v/{ident}.html" if p == "tiktok" else url,
                               publie_le=o.get("publiee_le"))
            self.c.execute("INSERT INTO top_videos VALUES (%s,%s,%s,%s,%s)", (vid, rang, cid, o["vues"], o["vues_par_jour"]))

    # ---- autres sources ----------------------------------------------------------------
    def series(self):
        for f in sorted((self.dossier / "cache_trends").glob("*.json")):
            d = lire_json(f)
            if d.get("widget") != "TIMESERIES":
                continue
            r = self.un("SELECT id FROM sujets WHERE cle = %s", (apify.slug(d["mot"]),))
            if not r:
                continue
            per = d["periode"]
            gran = "mois" if per.startswith("2004") else "jour" if per.startswith("today") else "semaine"
            pred = self.un("SELECT id FROM predictions WHERE sujet_id=%s AND %s LIKE '%%' || fin_fenetre::text",
                           (r[0], per)) if gran == "semaine" else None
            for p in d["reponse"]["default"]["timelineData"]:
                self.c.execute("INSERT INTO series_google (sujet_id, granularite, periode, telecharge_le, point, valeur, "
                               "partiel, prediction_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                               (r[0], gran, per, d["releve"],
                                datetime.fromtimestamp(int(p["time"]), timezone.utc).date(),
                                p["value"][0], bool(p.get("isPartial")), pred[0] if pred else None))

    def ecartes(self):
        f = self.dossier / "ecartes.json"
        for e in lire_json(f) if f.exists() else []:
            self.c.execute("INSERT INTO ecartes (mot, cle, raison, ecarte_le) VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                           (e["sujet"], apify.slug(e["sujet"]), e["raison"], e["date"]))

    def cycles(self):
        for f in sorted((self.dossier / "cycles").glob("*.json")):
            b = lire_json(f)
            if self.un("SELECT 1 FROM cycles WHERE jour = %s AND debut = %s", (b["jour"], b["debut"])):
                continue  # déjà chargé : on peut relancer le chargement sans doublon
            self.c.execute("INSERT INTO cycles (jour, debut, fin, mode, bilan) VALUES (%s,%s,%s,%s,%s)",
                           (b["jour"], b["debut"], b.get("fin"), b.get("mode", "standard"), json.dumps(b, ensure_ascii=False)))

    def detections(self, dossier):
        vus = set()
        for nom, statut in (("trends.json", None), ("watchlist.json", None), ("trends_rejected.json", "rejected")):
            f = Path(dossier) / nom
            # sans date de détection : celle du fichier, pour qu'un rechargement reconnaisse la ligne
            date_f = datetime.fromtimestamp(f.stat().st_mtime, timezone.utc).isoformat() if f.exists() else None
            for t in lire_json(f) if f.exists() else []:
                quand = t.get("detected_at") or date_f
                cle = (t["name"], quand)
                if cle in vus or self.un("SELECT 1 FROM detections WHERE nom = %s AND analyse_le = %s", cle):
                    continue
                vus.add(cle)
                mots = t.get("google_trends_keywords") or []
                sujet = self.un("SELECT id FROM sujets WHERE cle = %s", (apify.slug(mots[0]),)) if mots else None
                self.c.execute(
                    "INSERT INTO detections (analyse_le, nom, categorie, description, raison, mots_cles, mots_cles_youtube, "
                    "sources, nb_sources, nb_mentions, statut, raison_rejet, raison_exclusion, ce_qui_se_dit, origine, "
                    "preuves_urls, sujet_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (quand, t["name"],
                     t.get("category") if t.get("category") in ("food", "beverage") else None,
                     t.get("description"), t.get("reason"), mots, t.get("youtube_keywords") or [],
                     t.get("sources") or [], t.get("source_count"), t.get("mention_count"),
                     statut or t.get("status", "pending_google_trends"), t.get("reject_reason"),
                     t.get("exclusion_reason"), t.get("ce_qui_se_dit"),
                     json.dumps(t["origine"], ensure_ascii=False) if t.get("origine") else None,
                     t.get("evidence_urls") or [], sujet[0] if sujet else None))


def charger(url, dossier, anciens=(), vider=False, detection=SORTIES_DETECTION):
    """Charge le dossier de données dans la base. Renvoie le nombre de lignes par table."""
    # Pendant le chargement : cache des classements lu dans le dossier de données, et aucun
    # appel au LLM. Les deux sont rétablis à la fin, même en cas d'erreur.
    avant = (llm.DOSSIER, llm._json)

    def hors_ligne(*a, **k):
        raise llm.LLMEchec("hors ligne : pas d'appel au LLM pendant le chargement")
    llm.DOSSIER, llm._json = Path(dossier), hors_ligne
    try:
        return _charger(url, dossier, anciens, vider, detection)
    finally:
        llm.DOSSIER, llm._json = avant


def _charger(url, dossier, anciens, vider, detection):
    import psycopg
    with psycopg.connect(url) as conn, conn.cursor() as cur:
        if vider:
            cur.execute("TRUNCATE sujets, detections, ecartes, collectes, cycles RESTART IDENTITY CASCADE")
        ch = Chargeur(cur, dossier)
        fichiers = [Path(f) for f in anciens] + sorted((Path(dossier) / "sorties").glob("*.json"))
        for f in sorted(fichiers, key=lambda f: lire_json(f).get("veille", {}).get("dernier_releve", "")):
            d = lire_json(f)
            if d.get("ecarte"):
                continue
            sid = ch.sujet(d)
            ch.prediction(sid, d)
            ch.veille(sid, d)
        ch.series()
        ch.ecartes()
        ch.cycles()
        ch.detections(detection)
        if not (Path(dossier) / "sorties").exists():
            signaler(f"aucun dossier sorties/ dans {dossier}")
        bilan = {t: cur.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in (
            "sujets", "predictions", "veilles", "kpis", "regions", "manquants", "contenus", "mesures", "etiquettes",
            "top_videos", "series_google", "collectes", "ecartes", "cycles", "detections")}
    return bilan


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--dossier", default=str(DOSSIER), help="dossier de données de l'API (défaut : donnees_locales/)")
    a.add_argument("--ancien", action="append", default=[], help="JSON d'une veille passée, à ajouter")
    a.add_argument("--vider", action="store_true", help="vider les tables avant de charger")
    a.add_argument("--url", default=os.environ.get("DATABASE_URL"), help="adresse de la base (défaut : DATABASE_URL)")
    o = a.parse_args()
    if not o.url:
        sys.exit("DATABASE_URL absente : la mettre dans .env ou passer --url")
    bilan = charger(o.url, o.dossier, o.ancien, o.vider)
    print("Chargé :", ", ".join(f"{t} {n}" for t, n in bilan.items()))
    for s in signalements:
        print("  à savoir :", s)


if __name__ == "__main__":
    main()
