"""API Forecastro. `.venv/bin/uvicorn forecastro.api:app --port 8001`

POST /prediction {"mot_cle"} -> buzz ou tendance seulement, gratuit
POST /veille {"mot_cle"} -> met à jour la veille seulement, payant
POST /forecast {"mot_cle"} -> les deux ; chaque POST répond 202 + id
GET  /forecast/{id} -> en_cours, termine (resultat) ou erreur
POST /cycle/lundi {"mots": [...]} et /cycle/jeudi -> logique de la semaine (cycle.py)
GET  /ui/ -> mini interface (globe, carte, fiche du sujet)
POST /astra, POST /brief -> assistant et briefs (forecastro/astra/, forecastro/briefs/)
GET  /sujets, /ecartes -> mots suivis, mots écartés avec la raison
GET  /resultat/{mot_cle} -> dernier JSON réel déjà calculé (immédiat, gratuit)
"""
import json
import os
import threading
import uuid
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from forecastro import cycle, pipeline
from forecastro.astra.routes import router as astra_router
from forecastro.briefs.routes import router as briefs_router
from forecastro.prediction import modele
from forecastro.sources import apify

app = FastAPI(title="Forecastro")
# Sites autorisés à appeler l'API depuis un navigateur (front), séparés par des virgules.
ORIGINES = os.environ.get("CORS_ORIGINES", "http://localhost:5173,http://127.0.0.1:5173")
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in ORIGINES.split(",") if o.strip()],
                   allow_methods=["GET", "POST"], allow_headers=["Content-Type"])
app.include_router(astra_router)   # Data 1 : forecastro/astra/
app.include_router(briefs_router)  # Data 2 : forecastro/briefs/
taches, verrou = {}, threading.Lock()


class Prediction(BaseModel):
    mot_cle: str = Field(min_length=2, max_length=80, pattern=pipeline.MOT.pattern)
    categorie: Literal["food", "beverage"] | None = None
    refaire: bool = False  # recalculer même si la prédiction existe déjà


class Veille(BaseModel):
    mot_cle: str = Prediction.model_fields["mot_cle"]
    mode: Literal["standard", "large"] = "standard"  # large : jusqu'à 2 $ au lieu de 0,70 $


class Demande(Veille):
    categorie: Literal["food", "beverage"] | None = None


class Cycle(BaseModel):
    mode: Literal["standard", "large"] = "standard"
    simulation: bool = False  # vrai : renvoie ce qui serait fait, sans rien lancer


class CycleLundi(Cycle):
    mots: list[str] = Field(max_length=500)


def _travail(ident, f):
    t = taches[ident]
    try:
        t["resultat"] = f(lambda m: t.update(etape=m))
        t["statut"] = "termine"
    except Exception as e:  # l'erreur est rendue telle quelle, aucun résultat de secours
        t.update(statut="erreur", erreur=f"{type(e).__name__} : {e}")
    finally:
        verrou.release()


def _demarrer(mot_cle, f):
    if not verrou.acquire(blocking=False):
        raise HTTPException(409, "un calcul est déjà en cours")
    ident = uuid.uuid4().hex[:12]
    taches[ident] = {"statut": "en_cours", "mot_cle": mot_cle}
    threading.Thread(target=_travail, args=(ident, f), daemon=True).start()
    return {"id": ident, "suivi": f"/forecast/{ident}"}


@app.get("/health")
def health():
    return {"status": "ok", "modele": modele.FICHIER.exists(), "en_cours": verrou.locked()}


@app.post("/prediction", status_code=202)
def prediction(d: Prediction):
    """Buzz ou tendance seulement. Gratuit. Déjà calculée : rendue telle quelle."""
    return _demarrer(d.mot_cle, lambda log: pipeline.predire(d.mot_cle, d.categorie, log, d.refaire))


@app.post("/veille", status_code=202)
def veille(d: Veille):
    """Met à jour la veille seulement (payant). Il faut une prédiction existante."""
    if not pipeline._lire(d.mot_cle):
        raise HTTPException(404, "pas encore de prédiction : appeler d'abord POST /prediction")
    return _demarrer(d.mot_cle, lambda log: pipeline.veiller(d.mot_cle, log, d.mode))


@app.post("/forecast", status_code=202)
def lancer(d: Demande):
    """Prédiction (si elle manque) puis veille (payant)."""
    return _demarrer(d.mot_cle, lambda log: pipeline.executer(d.mot_cle, d.categorie, log, d.mode))


def _cycle(jour, d, mots=()):
    if d.simulation:
        return JSONResponse(cycle.plan(jour, mots))
    return _demarrer(f"cycle {jour}", lambda log: cycle.executer(jour, mots, d.mode, log))


@app.post("/cycle/lundi", status_code=202)
def cycle_lundi(d: CycleLundi):
    """Nouveaux mots : prédiction + veille. Mots déjà suivis : veille (payant)."""
    return _cycle("lundi", d, d.mots)


@app.post("/cycle/jeudi", status_code=202)
def cycle_jeudi(d: Cycle):
    """Veille de tous les mots suivis (payant)."""
    return _cycle("jeudi", d)


@app.get("/sujets")
def sujets():
    return cycle.sujets()


@app.get("/ecartes")
def ecartes():
    return cycle.ecartes()


@app.get("/forecast/{ident}")
def suivi(ident: str):
    if ident not in taches:
        raise HTTPException(404, "identifiant inconnu")
    return taches[ident]


@app.get("/resultat/{mot_cle}")
def resultat(mot_cle: str):
    f = pipeline.SORTIES / f"{apify.slug(mot_cle)}.json"
    if not f.exists():
        raise HTTPException(404, "aucun résultat enregistré pour ce mot-clé")
    return json.loads(f.read_text())


# Interface de test : servie par l'API, elle lit /sujets et /resultat.
app.mount("/ui", StaticFiles(directory=Path(__file__).parent / "web", html=True), name="ui")
