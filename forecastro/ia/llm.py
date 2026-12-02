"""Appel au LLM (Groq), commun à ASTRA et aux briefs.

Chaque développeur met SA clé dans GROQ_API_KEY : le plan gratuit est limité par compte.
"""
import os
import time

import requests
from dotenv import load_dotenv

from forecastro.chemins import RACINE

load_dotenv(RACINE / ".env")
MODELE = os.environ.get("LLM_MODELE", "openai/gpt-oss-120b")
ATTENTE_MAX = 25  # secondes : au-delà, on dit que c'est saturé plutôt que de faire attendre


class LLMIndisponible(RuntimeError):
    """Le LLM n'a pas répondu (saturé, coupure, clé absente). Message lisible par un humain."""


def discuter(messages, outils=None, modele=None, reflexion="medium", max_tokens=1200,
             json_attendu=False):
    """Envoie une conversation au LLM et renvoie son message :
    {"content": "...", "tool_calls": [...] (si outils)}.

    messages : [{"role": "system" | "user" | "assistant" | "tool", "content": "..."}]
    outils   : liste d'outils au format OpenAI (facultatif)
    """
    cle = os.environ.get("GROQ_API_KEY")
    if not cle:
        raise LLMIndisponible("GROQ_API_KEY absente du .env")
    corps = {"model": modele or MODELE, "temperature": 0, "reasoning_effort": reflexion,
             "messages": messages, "max_completion_tokens": max_tokens}
    if outils:
        corps.update(tools=outils, tool_choice="auto")
    if json_attendu:
        corps["response_format"] = {"type": "json_object"}
    attendu, r = 0.0, None
    for _ in range(4):
        try:
            r = requests.post("https://api.groq.com/openai/v1/chat/completions", json=corps,
                              headers={"Authorization": f"Bearer {cle}"}, timeout=60)
        except requests.RequestException as e:
            raise LLMIndisponible(f"LLM injoignable ({type(e).__name__})")
        if r.status_code == 200:
            return r.json()["choices"][0]["message"]
        if r.status_code == 429:
            pause = float(r.headers.get("retry-after", 10)) + 0.5
            if attendu + pause > ATTENTE_MAX:
                raise LLMIndisponible("LLM saturé, réessayez dans une minute")
            time.sleep(pause)
            attendu += pause
        elif r.status_code != 400:  # 400 : appel d'outil mal formé par le modèle, on réessaie
            break
    raise LLMIndisponible(f"LLM indisponible (HTTP {r.status_code})")
