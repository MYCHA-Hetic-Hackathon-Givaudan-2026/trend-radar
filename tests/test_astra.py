"""ASTRA, sans LLM ni base : un faux LLM joue un scénario, une fausse base répond aux requêtes.
Le dernier test lit la vraie base si ASTRA_TEST_DATABASE_URL pointe vers une base chargée
(rôle astra_lecture) ; sinon il est sauté."""
import json
import os

import pytest

from forecastro import donnees
from forecastro.astra import agent

INDICATEURS = [{"code": "youtube_commentaires.part_positifs_6m", "libelle": "Part de commentaires positifs",
                "unite": "part", "periode_jours": 182, "question": "Les gens aiment-ils ce sujet ?",
                "limites": None}]
SUJETS = [{"mot": "dot cake", "categorie": "food", "label": "buzz", "verdict_serre": True,
           "derniere_veille": "2026-12-01"}]
KPI = [{"mot": "dot cake", "valeur": 0.08, "n": 92, "attention": "petit échantillon"}]


@pytest.fixture
def base(monkeypatch):
    lancees = []
    monkeypatch.setattr(agent, "CACHE", {})

    def requete(sql, params=None, astra=True, lignes_max=200):
        assert astra
        lancees.append(sql)
        if "FROM indicateurs" in sql:
            return INDICATEURS
        if "FROM v_sujets" in sql:
            return SUJETS
        if "v_kpis" in sql:
            return KPI
        if "drop" in sql.lower():
            raise ValueError("une seule requête SELECT est permise")
        return []
    monkeypatch.setattr(donnees, "requete", requete)
    return lancees


def appel(nom, **args):
    return {"tool_calls": [{"id": nom, "type": "function",
                            "function": {"name": nom, "arguments": json.dumps(args)}}]}


def faux_llm(*scenario):
    restant, vus = list(scenario), []

    def discuter(messages, outils=None, **k):
        vus.append([dict(m) for m in messages])
        return restant.pop(0)
    discuter.vus = vus
    return discuter


def test_reponse_verifiee(base):
    llm = faux_llm(appel("executer_sql", requete="SELECT mot, valeur, n FROM v_kpis LIMIT 3"),
                   appel("ouvrir_signal", mot="Dot cake"),
                   {"content": "Dot cake a 8 % de commentaires positifs, sur 92 vidéos (petit échantillon)."})
    r = agent.repondre("Les gens aiment-ils dot cake ?", discuter=llm)
    assert r["verifie"] and "8 %" in r["reponse"] and r["propositions"] == []
    assert r["sources"] == [{"requete": "SELECT mot, valeur, n FROM v_kpis LIMIT 3", "nb_lignes": 1}]
    assert r["actions"] == [{"type": "ouvrir", "sujet": "dot cake"}]
    systeme = llm.vus[0][0]["content"]
    assert "v_kpis" in systeme and "Les gens aiment-ils ce sujet ?" in systeme
    assert "dot cake (buzz, verdict fragile)" in systeme  # le verdict fragile vient de la base


def test_chiffre_invente_corrige_puis_refuse(base):
    sql = appel("executer_sql", requete="SELECT valeur FROM v_kpis LIMIT 1")
    llm = faux_llm(sql, {"content": "92 % des gens aiment."}, {"content": "8 % des commentaires sont positifs."})
    r = agent.repondre("Aime-t-on dot cake ?", discuter=llm)
    assert r["verifie"] and "8 %" in r["reponse"]
    assert "92 %" in llm.vus[2][-1]["content"]  # la correction a été demandée
    llm = faux_llm(sql, {"content": "92 % aiment."}, {"content": "Toujours 92 %."})
    r = agent.repondre("Aime-t-on dot cake ?", discuter=llm)
    assert not r["verifie"] and r["reponse"] == agent.REFUS and r["non_justifies"] == ["92 %"]


def test_question_floue(base):
    llm = faux_llm(appel("proposer_questions", message="Plusieurs sens possibles.",
                         questions=["Quel sujet a le plus de commentaires positifs ?",
                                    "Quel sujet a le plus de vues TikTok (indicateur vues_nouvelles_videos_7j) ?",
                                    "x", "y"]))
    r = agent.repondre("Quel plat est le plus apprécié ?", discuter=llm)
    assert r["propositions"][:2] == ["Quel sujet a le plus de commentaires positifs ?",
                                     "Quel sujet a le plus de vues TikTok ?"]
    assert len(r["propositions"]) == 3 and r["sources"] == []


def test_erreur_sql_et_sujet_inconnu(base):
    llm = faux_llm(appel("executer_sql", requete="DROP TABLE sujets"), appel("ouvrir_signal", mot="pizza"),
                   {"content": "Je n'ai pas cette donnée."})
    r = agent.repondre("Supprime tout", discuter=llm)
    assert r["verifie"] and r["actions"] == [] and r["sources"] == []
    outils = [m["content"] for m in llm.vus[-1] if m["role"] == "tool"]
    assert outils[0].startswith("erreur") and outils[1] == "sujet inconnu"


def test_trop_de_tours(base):
    llm = faux_llm(*[appel("executer_sql", requete="SELECT 1")] * agent.TOURS_MAX)
    r = agent.repondre("?", discuter=llm)
    assert not r["verifie"] and r["reponse"] == agent.TROP_LONG


def test_route(base, monkeypatch):
    from fastapi.testclient import TestClient

    from forecastro import api
    from forecastro.ia import llm
    c = TestClient(api.app)
    monkeypatch.setattr(llm, "discuter", faux_llm({"content": "Je n'ai pas cette donnée."}))
    r = c.post("/astra", json={"question": "Quel est le prix ?", "sujet_ouvert": "dot cake"})
    assert r.status_code == 200 and r.json()["reponse"] == "Je n'ai pas cette donnée."

    def sature(*a, **k):
        raise llm.LLMIndisponible("LLM saturé, réessayez dans une minute")
    monkeypatch.setattr(llm, "discuter", sature)
    r = c.post("/astra", json={"question": "Bonjour ?"})
    assert r.status_code == 503 and "saturé" in r.json()["detail"]
    assert c.post("/astra", json={"question": "x"}).status_code == 422


def test_cache(base, monkeypatch):
    from forecastro.ia import llm
    appels = []

    def discuter(messages, **k):
        appels.append(1)
        return {"content": "Je n'ai pas cette donnée."}
    monkeypatch.setattr(llm, "discuter", discuter)
    assert not agent.repondre("Quel est le prix ?")["en_cache"]
    assert agent.repondre("  quel est le PRIX  ")["en_cache"] and len(appels) == 1
    assert not agent.repondre("Quel est le prix ?", sujet_ouvert="dot cake")["en_cache"]
    SUJETS[0]["derniere_veille"] = "2026-12-04"  # nouvelle veille : on redemande au LLM
    try:
        assert not agent.repondre("Quel est le prix ?")["en_cache"] and len(appels) == 3
    finally:
        SUJETS[0]["derniere_veille"] = "2026-12-01"


BASE = os.environ.get("ASTRA_TEST_DATABASE_URL")


@pytest.mark.skipif(not BASE, reason="ASTRA_TEST_DATABASE_URL absente")
def test_vraie_base(monkeypatch):
    monkeypatch.setenv("ASTRA_DATABASE_URL", BASE)
    texte, connu = agent.contexte()
    assert len(connu["indicateurs"]) == 11 and connu["sujets"]
    lignes = agent._propre(donnees.requete("SELECT mot, valeur FROM v_kpis LIMIT 2"))
    assert isinstance(lignes[0]["valeur"], float)  # Decimal converti
    for interdit in ("SELECT * FROM sujets", "SELECT * FROM contenus", "SELECT pg_sleep(6)"):
        with pytest.raises(ValueError):
            donnees.requete(interdit)
    with pytest.raises(ValueError):
        donnees.requete("WITH x AS (DELETE FROM indicateurs RETURNING 1) SELECT * FROM x")
