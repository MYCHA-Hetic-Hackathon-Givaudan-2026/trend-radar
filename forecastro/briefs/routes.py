"""Route des briefs. Emplacement réservé : à remplacer par l'implémentation (Data 2)."""
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(tags=["Briefs"])

PUBLICS_DISPONIBLES = ("managers", "commerciaux", "creatifs")
PUBLICS_PLUS_TARD = ("laboratoires", "supply")


class DemandeBrief(BaseModel):
    mot_cle: str = Field(min_length=2, max_length=80)
    public: Literal["managers", "commerciaux", "creatifs", "laboratoires", "supply"]


@router.post("/brief")
def brief(d: DemandeBrief):
    """Brief rédigé pour un public, à partir des données du sujet. Réponse prévue :
    {sujet, public, sections: [{titre, points}], sources, genere_le, verifie}."""
    if d.public in PUBLICS_PLUS_TARD:
        raise HTTPException(501, "Bientôt disponible : données manquantes (goût, matières premières, prix)")
    raise HTTPException(501, "Les briefs sont en cours de développement")
