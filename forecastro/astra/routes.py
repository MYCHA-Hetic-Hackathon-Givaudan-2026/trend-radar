"""Route de l'assistant ASTRA (Data 1)."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from forecastro.donnees import BaseIndisponible
from forecastro.ia.llm import LLMIndisponible

router = APIRouter(tags=["ASTRA"])


class Question(BaseModel):
    question: str = Field(min_length=2, max_length=500)
    sujet_ouvert: str | None = Field(default=None, max_length=80)


@router.post("/astra")
def astra(q: Question):
    """Répond à une question sur les signaux, à partir de la base.

    Réponse : `reponse` (texte), `propositions` (questions précises si la question est floue,
    à afficher en boutons), `sources` (requêtes lancées), `actions` (`{"type": "ouvrir", "sujet"}`
    pour afficher une fiche), `verifie` (tous les chiffres viennent des données).
    `503` si le LLM ou la base ne répond pas."""
    from forecastro.astra.agent import repondre
    try:
        return repondre(q.question.strip(), q.sujet_ouvert)
    except (LLMIndisponible, BaseIndisponible) as e:
        raise HTTPException(503, str(e))
