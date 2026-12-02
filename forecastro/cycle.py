"""Logique de la semaine (déclenchée par le tech, ex. cron) :

- lundi : liste des mots de la semaine -> prédiction + veille des nouveaux (et nouvel
  essai des écartés présents dans la liste), puis veille de tous les mots déjà suivis ;
- jeudi : veille de tous les mots suivis.

Les mots passent un par un ; une erreur sur l'un n'arrête pas les autres.
"""
import json
import os
from datetime import datetime, timezone

from forecastro import pipeline as P
from forecastro.chemins import DOSSIER
from forecastro.sources.apify import slug

CYCLES = DOSSIER / "cycles"


def sujets():
    """Mots suivis : ceux qui ont une prédiction enregistrée."""
    out = []
    for f in sorted(P.SORTIES.glob("*.json")):
        d = json.loads(f.read_text())
        out.append({"sujet": d["sujet"], "categorie": d["categorie"],
                    "label": d["prediction"]["label"], "t0": d["prediction"]["t0"],
                    "detecte_le": d["detecte_le"],
                    "dernier_releve": d.get("veille", {}).get("dernier_releve")})
    return out


def ecartes():
    return json.loads(P.ECARTES.read_text()) if P.ECARTES.exists() else []


def plan(jour, mots=()):
    """Ce que le cycle va faire, sans rien lancer."""
    suivis = [s["sujet"] for s in sujets()]
    connus = {slug(s) for s in suivis}
    nouveaux, invalides = [], []
    if jour == "lundi":
        for m in mots:
            m = " ".join(m.lower().split())
            if not P.MOT.match(m) or not slug(m):
                invalides.append(m)
            elif slug(m) not in connus:  # « Banana-Bread  Latte » = « banana bread latte »
                connus.add(slug(m))
                nouveaux.append(m)
    deja = {slug(e["sujet"]) for e in ecartes()}
    return {"jour": jour, "nouveaux": nouveaux,
            "dont_deja_ecartes": [m for m in nouveaux if slug(m) in deja],
            "a_actualiser": suivis, "invalides": invalides}


def executer(jour, mots=(), mode="standard", log=print):
    p = plan(jour, mots)
    bilan = {"jour": jour, "debut": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "nouveaux": [], "actualises": [], "ecartes": [],
             "erreurs": [{"sujet": m, "etape": "lecture", "raison": "mot invalide"}
                         for m in p["invalides"]]}
    total, fait = len(p["nouveaux"]) + len(p["a_actualiser"]), 0

    def suivi(m):
        return lambda e: log(f"{fait}/{total} {m} : {e}")

    for m in p["nouveaux"]:
        fait += 1
        etape = "prediction"
        try:
            r = P.predire(m, log=suivi(m))
            if r.get("ecarte"):
                bilan["ecartes"].append({"sujet": m, "raison": r["raison"]})
                continue
            etape = "veille"  # si elle échoue, la prédiction reste et le mot est suivi
            P.veiller(m, suivi(m), mode)
            bilan["nouveaux"].append({"sujet": m, "label": r["prediction"]["label"]})
        except Exception as e:
            bilan["erreurs"].append({"sujet": m, "etape": etape,
                                     "raison": f"{type(e).__name__} : {e}"})
    for m in p["a_actualiser"]:
        fait += 1
        try:
            P.veiller(m, suivi(m), mode)
            bilan["actualises"].append(m)
        except Exception as e:
            bilan["erreurs"].append({"sujet": m, "etape": "veille",
                                     "raison": f"{type(e).__name__} : {e}"})
    bilan["fin"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    CYCLES.mkdir(parents=True, exist_ok=True)
    f = CYCLES / f"{bilan['debut'][:10]}_{jour}.json"
    f.write_text(json.dumps(bilan, ensure_ascii=False, indent=2))
    bilan["base"] = charger_base(log)
    f.write_text(json.dumps(bilan, ensure_ascii=False, indent=2))
    return bilan


def charger_base(log=print):
    """Copie les résultats dans la base PostgreSQL (si DATABASE_URL existe), pour ASTRA et les
    briefs. Sans appel payant. Un échec ne fait pas échouer le cycle : il est noté dans le bilan."""
    url = os.environ.get("DATABASE_URL")
    if not url:
        return "non configurée (DATABASE_URL absente)"
    try:
        from db.charger import charger
        charger(url, DOSSIER)
        log("base à jour")
        return "à jour"
    except Exception as e:
        log(f"base non mise à jour : {e}")
        return f"non mise à jour : {type(e).__name__} : {str(e)[:200]}"
