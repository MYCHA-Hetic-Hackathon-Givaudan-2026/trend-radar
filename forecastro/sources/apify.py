"""Appels Apify avec garde-fous de coût et sauvegarde des données brutes.

Plafonds : RELEVE_MAX par relevé complet (tous actors), MOIS_MAX par mois.
Avant chaque appel on suppose le pire (le plafond de l'appel) : si la somme
peut dépasser, l'appel est refusé.
"""
import json
import os
import re
import time
import unicodedata
from datetime import datetime, timezone

import requests
from dotenv import load_dotenv

from forecastro.chemins import DOSSIER, RACINE

load_dotenv(RACINE / ".env")
API = "https://api.apify.com/v2"
RELEVE_MAX = 0.70        # relevé normal
RELEVE_MAX_LARGE = 2.00  # mode large, à la demande
MOIS_MAX = 4.50
BRUT = DOSSIER / "brut"


def slug(sujet):
    s = unicodedata.normalize("NFKD", sujet.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")


class BudgetDepasse(RuntimeError):
    pass


class ActorEchec(RuntimeError):
    pass


def _appel(methode, chemin, **kw):
    r = requests.request(methode, API + chemin, timeout=90,
                         headers={"Authorization": f"Bearer {os.environ['APIFY_TOKEN']}"}, **kw)
    if r.status_code >= 400:
        raise ActorEchec(f"Apify HTTP {r.status_code} : {r.text[:300]}")
    return r.json()


def compte():
    """Plan et dépense du mois, lus chez Apify."""
    moi = _appel("GET", "/users/me")["data"]
    lim = _appel("GET", "/users/me/limits")["data"]
    return {"plan": (moi.get("plan") or {}).get("id"),
            "depense_mois": lim["current"]["monthlyUsageUsd"],
            "limite_mois": lim["limits"]["maxMonthlyUsageUsd"]}


class Releve:
    """Un relevé d'un sujet et d'un jour : additionne les coûts réels, garde le brut.

    Le journal runs.json garde aussi les runs échoués : relancer le même jour ne
    remet pas le compteur à zéro.
    """

    def __init__(self, sujet, dossier=None, large=False):
        self.sujet = sujet
        self.maxi = RELEVE_MAX_LARGE if large else RELEVE_MAX
        self.horodatage = datetime.now(timezone.utc)
        self.dossier = dossier or BRUT / slug(sujet) / (self.horodatage.strftime("%Y-%m-%d") + ("_large" if large else ""))
        self._journal = self.dossier / "runs.json"
        self.runs = json.loads(self._journal.read_text()) if self._journal.exists() else []

    @property
    def depense(self):
        return sum(r["cout"] for r in self.runs)

    def _sauver(self):
        self.dossier.mkdir(parents=True, exist_ok=True)
        self._journal.write_text(json.dumps(self.runs, indent=1))

    def actualiser(self):
        """Relit les coûts : Apify les met à jour jusqu'à ~1 min après la fin d'un run."""
        for r in self.runs:
            c = _appel("GET", f"/actor-runs/{r['id']}")["data"].get("usageTotalUsd") or 0
            r["cout"] = max(r["cout"], float(c))
        self._sauver()
        return self.depense

    def lancer(self, source, actor, entree, prevu, plafond_min=0.02):
        """Lance un actor (ou relit le brut du jour) -> (résultats, date du relevé).

        prevu = nombre maximal de résultats x prix. plafond_min = minimum exigé par
        l'actor pour son plafond ; le contrôle du budget se fait sur `prevu`.
        """
        f = self.dossier / f"{source}.json"
        if f.exists():
            d = json.loads(f.read_text())
            return d["items"], datetime.fromisoformat(d["releve"])
        if self.runs:
            self.actualiser()
        if self.depense + prevu > self.maxi:
            raise BudgetDepasse(f"budget du relevé : {self.depense:.2f} $ dépensés + {prevu:.2f} $ "
                                f"prévus > {self.maxi} $")
        mois = compte()["depense_mois"]
        if mois + prevu > MOIS_MAX:
            raise BudgetDepasse(f"budget du mois : {mois:.2f} $ dépensés + {prevu:.2f} $ prévus "
                                f"> {MOIS_MAX} $")
        maintenant = datetime.now(timezone.utc)
        run = _appel("POST", f"/acts/{actor.replace('/', '~')}/runs", json=entree,
                     params={"maxTotalChargeUsd": round(max(prevu * 1.1, plafond_min), 3),
                             "timeout": 900})["data"]
        self.runs.append({"source": source, "id": run["id"], "cout": 0.0})
        self._sauver()
        debut = time.time()
        while run["status"] in ("READY", "RUNNING", "TIMING-OUT", "ABORTING"):
            if time.time() - debut > 1000:
                _appel("POST", f"/actor-runs/{run['id']}/abort")
                debut = time.time()
            time.sleep(5)
            run = _appel("GET", f"/actor-runs/{run['id']}")["data"]
        time.sleep(45)  # le coût final arrive nettement après la fin
        self.actualiser()
        items = _appel("GET", f"/datasets/{run['defaultDatasetId']}/items", params={"clean": "1"})
        if run["status"] != "SUCCEEDED":
            raise ActorEchec(f"run {run['status']} ({run.get('statusMessage')})")
        f.write_text(json.dumps({"source": source, "actor": actor, "entree": entree,
                                 "releve": maintenant.isoformat(), "items": items},
                                ensure_ascii=False))
        return items, maintenant
