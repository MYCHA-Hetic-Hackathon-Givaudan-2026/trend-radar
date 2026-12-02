"""Route des briefs (Data 2) : POST /brief.

Demande :  {"mot_cle": "dot cake", "public": "managers", "refaire": false}
    public : "managers" | "commerciaux" | "creatifs"
             ("laboratoires" et "supply" : 501, bientôt disponible)
    refaire : facultatif ; vrai = ne pas reprendre le brief en cache (nouvel appel au LLM)

Réponse 200 (format annoncé au tech) :
{
  "sujet": "dot cake",
  "public": "managers",
  "sections": [{"titre": "En bref", "points": ["…", "…"]}, …],   # ordre fixe par public
  "sources": [{"type": "kpi" | "prediction" | "regions" | "contenu" | "commentaires",
               "detail": "…", "date": "…", "url": "…" (contenus seulement)}],
  "genere_le": "2026-12-02T10:00:00+00:00",
  "verifie": true,          # chaque nombre du texte vient des données lues en base
  "avertissements": ["…"]   # points retirés (nombre non justifié), verdict serré, veille absente
}
Sections par public : forecastro/briefs/publics.py.

Erreurs : 404 sujet absent de la base ou écarté par Forecastro (avec la raison) ;
422 public inconnu ; 501 public pas encore disponible ; 503 base ou LLM indisponible.
"""
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from forecastro import donnees
from forecastro.briefs import generation
from forecastro.ia.llm import LLMIndisponible

router = APIRouter(tags=["Briefs"])

PUBLICS_DISPONIBLES = ("managers", "commerciaux", "creatifs")
PUBLICS_PLUS_TARD = ("laboratoires", "supply")


class DemandeBrief(BaseModel):
    mot_cle: str = Field(min_length=2, max_length=80)
    public: Literal["managers", "commerciaux", "creatifs", "laboratoires", "supply"]
    refaire: bool = False


@router.post("/brief")
def brief(d: DemandeBrief):
    """Brief rédigé pour un public, à partir des seules données du sujet en base. Chaque nombre
    est vérifié ; un point contenant un nombre non justifié est retiré (voir avertissements)."""
    if d.public in PUBLICS_PLUS_TARD:
        raise HTTPException(501, "Bientôt disponible : données manquantes (goût, matières premières, prix)")
    try:
        return generation.generer(d.mot_cle, d.public, d.refaire)
    except generation.SujetInconnu as e:
        raise HTTPException(404, str(e))
    except donnees.BaseIndisponible as e:
        raise HTTPException(503, f"Base de données indisponible : {e}")
    except LLMIndisponible as e:
        raise HTTPException(503, str(e))
