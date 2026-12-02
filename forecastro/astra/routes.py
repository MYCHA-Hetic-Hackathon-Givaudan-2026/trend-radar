"""Route de l'assistant. Emplacement réservé : à remplacer par l'implémentation (Data 1)."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(tags=["ASTRA"])


class Question(BaseModel):
    question: str = Field(min_length=2, max_length=500)
    sujet_ouvert: str | None = Field(default=None, max_length=80)


@router.post("/astra")
def astra(q: Question):
    """Répond à une question sur les signaux, à partir de la base. Réponse prévue :
    {reponse, propositions, sources, actions, verifie}."""
    raise HTTPException(501, "ASTRA est en cours de développement")
