"""Mot-clé -> JSON Forecastro : prédiction (gratuite) et veille (payante), séparables.
`python -m forecastro.pipeline "banana bread latte"`"""
import json
import re
import sys
from datetime import date, datetime, timezone

from forecastro.chemins import DOSSIER
from forecastro.prediction import modele
from forecastro.prediction.t0 import analyser
from forecastro.sources import apify, llm
from forecastro.sources.trends import Trends
from forecastro.veille import collecte

SORTIES, ECARTES = DOSSIER / "sorties", DOSSIER / "ecartes.json"
MOT = re.compile(r"^\w[\w '&-]{1,79}$")  # accents admis


def _ecarter(sujet, raison):
    tous = json.loads(ECARTES.read_text()) if ECARTES.exists() else []
    tous = [e for e in tous if e["sujet"] != sujet]
    tous.append({"sujet": sujet, "raison": raison, "date": date.today().isoformat()})
    ECARTES.parent.mkdir(parents=True, exist_ok=True)
    ECARTES.write_text(json.dumps(tous, ensure_ascii=False, indent=2))
    return {"sujet": sujet, "ecarte": True, "raison": raison}


def _lire(sujet):
    f = SORTIES / f"{apify.slug(sujet)}.json"
    return json.loads(f.read_text()) if f.exists() else None


def _ecrire(out):
    SORTIES.mkdir(parents=True, exist_ok=True)
    f = SORTIES / f"{apify.slug(out['sujet'])}.json"
    f.write_text(json.dumps(out, ensure_ascii=False, indent=2))
    return out


def _normaliser(sujet):
    sujet = " ".join(sujet.lower().split())
    if not apify.slug(sujet):
        raise ValueError("mot-clé vide")
    return sujet


SANS_VEILLE = [{"champ": "veille", "raison": "pas encore lancée"}]


class SansPrediction(LookupError):
    pass


class VeilleVide(RuntimeError):
    """Aucune source sociale n'a répondu : on garde la veille précédente."""


def predire(sujet, categorie=None, log=print, refaire=False):
    """Prédiction seule (gratuite). Déjà faite : relue telle quelle, sauf `refaire`.
    La veille déjà enregistrée est conservée."""
    sujet = _normaliser(sujet)
    avant = _lire(sujet)
    if avant and not refaire:
        return avant
    with Trends() as t:
        log("google trends : courbe mensuelle")
        a = analyser(t.mensuelle(sujet))
        if "ecarte" in a:
            return _ecarter(sujet, a["ecarte"])
        q = llm.qualifier(sujet)
        if q["marque"]:
            return _ecarter(sujet, "nom de marque (avis du LLM)")
        log(f"t0 = {a['t0']}, courbe hebdo")
        h = t.hebdo(sujet, date.fromisoformat(a["fin_fenetre"]))
    pred = {**modele.charger().predire([p["v"] for p in h]), "t0": a["t0"],
            "fenetre": "hebdo 3 ans, fin T0+2"}
    if a["avertissements"]:
        pred["avertissements"] = a["avertissements"]
    avant = avant or {}
    out = {"sujet": sujet, "categorie": categorie or avant.get("categorie") or q["categorie"],
           "detecte_le": avant.get("detecte_le") or datetime.now(timezone.utc).date().isoformat(),
           "prediction": pred}
    if "veille" in avant:
        out["veille"] = avant["veille"]
    out["manquants"] = avant.get("manquants", SANS_VEILLE)
    if ECARTES.exists():  # le mot n'est plus écarté
        ECARTES.write_text(json.dumps([e for e in json.loads(ECARTES.read_text())
                                       if e["sujet"] != sujet], ensure_ascii=False, indent=2))
    return _ecrire(out)


def veiller(sujet, log=print, mode="standard"):
    """Veille seule (payante) : remplace la veille, ne touche pas à la prédiction."""
    sujet = _normaliser(sujet)
    out = _lire(sujet)
    if not out:
        raise SansPrediction(f"« {sujet} » n'a pas encore de prédiction")
    with Trends() as t:
        log("google trends : jours et régions")
        gt = {"jour": t.journaliere(sujet), "regions": t.regions(sujet, "today 3-m")}
    manquants = []
    veille, cout = collecte.relever(sujet, gt, manquants, log, mode)
    log(f"coût Apify du relevé : {cout:.3f} $")
    if "veille" in out and not set(veille["kpis"]) - {"google_trends"}:
        raise VeilleVide("aucune source sociale disponible, veille précédente gardée : "
                         + " ; ".join(f"{m['champ']} ({m['raison']})" for m in manquants)[:400])
    return _ecrire({**{k: out[k] for k in ("sujet", "categorie", "detecte_le", "prediction")},
                    "veille": veille, "manquants": manquants})


def executer(sujet, categorie=None, log=print, mode="standard"):
    """Les deux à la suite ; la prédiction n'est calculée que si elle manque."""
    p = predire(sujet, categorie, log)
    return p if p.get("ecarte") else veiller(sujet, log, mode)


if __name__ == "__main__":
    large = "--large" in sys.argv
    mot = " ".join(a for a in sys.argv[1:] if a != "--large")
    print(json.dumps(executer(mot, mode="large" if large else "standard"), ensure_ascii=False, indent=2))
