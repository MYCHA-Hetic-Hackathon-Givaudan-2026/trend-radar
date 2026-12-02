"""Fichiers communs : vérification des chiffres, appel au LLM, lecture et chargement de la base.
Les tests de base de données tournent si TEST_DATABASE_URL pointe vers une base VIDE de test
(ils créent le schéma eux-mêmes) ; sinon ils sont sautés."""
import json
import os
import shutil
from pathlib import Path
from types import SimpleNamespace as N

import pytest

from forecastro.ia import llm
from forecastro.ia.verification import non_justifies

RACINE = Path(__file__).resolve().parent.parent


def test_verification():
    d = {"valeur": 0.08, "valeur_avant": 0.175, "n": 92, "variation_pts": -9.5, "vues": 40059949}
    assert non_justifies("8 % de positifs (avant 17,5 %), sur 92 vidéos, −9,5 points, 40 millions de vues.", [d]) == []
    assert non_justifies("92 % aiment.", [d]) == ["92 %"]
    assert non_justifies("Score de 87 %.", [d, "question sans chiffre"]) == ["87 %"]


def test_llm(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "x")
    rep = [N(status_code=429, headers={"retry-after": "1"}), N(status_code=200, headers={},
           json=lambda: {"choices": [{"message": {"content": "ok"}}]})]
    monkeypatch.setattr(llm.requests, "post", lambda *a, **k: rep.pop(0))
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    assert llm.discuter([{"role": "user", "content": "x"}])["content"] == "ok"
    monkeypatch.setattr(llm.requests, "post", lambda *a, **k: N(status_code=429, headers={"retry-after": "60"}))
    with pytest.raises(llm.LLMIndisponible, match="saturé"):
        llm.discuter([{"role": "user", "content": "x"}])
    monkeypatch.delenv("GROQ_API_KEY")
    with pytest.raises(llm.LLMIndisponible, match="GROQ_API_KEY"):
        llm.discuter([])


def test_routes_reservees():
    from fastapi.testclient import TestClient

    from forecastro import api
    c = TestClient(api.app)
    assert c.post("/brief", json={"mot_cle": "dot cake", "public": "managers"}).status_code == 503  # sans base
    r = c.post("/brief", json={"mot_cle": "dot cake", "public": "supply"})
    assert r.status_code == 501 and "Bientôt" in r.json()["detail"]
    assert c.post("/brief", json={"mot_cle": "dot cake", "public": "rh"}).status_code == 422


BASE = os.environ.get("TEST_DATABASE_URL")


@pytest.mark.skipif(not BASE, reason="TEST_DATABASE_URL absente")
def test_chargement_et_lecture(tmp_path, monkeypatch):
    import psycopg

    from db import charger
    from forecastro import donnees
    with psycopg.connect(BASE, autocommit=True) as c:
        c.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public")
        c.execute((RACINE / "db" / "schema.sql").read_text())
    shutil.copytree(RACINE / "exemples", tmp_path / "sorties")
    bilan = charger.charger(BASE, tmp_path, detection=tmp_path / "rien")
    assert bilan["sujets"] == 3 and bilan["veilles"] == 3 and bilan["kpis"] >= 30 and bilan["top_videos"] == 30
    assert charger.charger(BASE, tmp_path, vider=True, detection=tmp_path / "rien") == bilan
    # relancer le chargement (fin de cycle) ne crée pas de doublon, même sans date de détection
    (tmp_path / "cycles").mkdir()
    (tmp_path / "cycles" / "c.json").write_text(json.dumps({"jour": "jeudi", "debut": "2026-12-03T06:00:00+00:00"}))
    (tmp_path / "det").mkdir()
    (tmp_path / "det" / "trends.json").write_text(json.dumps([{"name": "Ube latte", "category": "beverage"}]))
    deux = charger.charger(BASE, tmp_path, detection=tmp_path / "det")
    assert deux["cycles"] == 1 and deux["detections"] == 1
    assert charger.charger(BASE, tmp_path, detection=tmp_path / "det") == deux
    from forecastro.sources import llm as llm_veille
    assert llm_veille._json.__name__ == "_json"  # l'appel au LLM est bien rétabli
    monkeypatch.setenv("DATABASE_URL", BASE)
    monkeypatch.setenv("ASTRA_DATABASE_URL", BASE)
    assert [s["mot"] for s in donnees.lister_sujets()] == ["banana bread latte", "blanket dumplings", "dot cake"]
    assert donnees.lire_sujet("Dot-Cake") == json.loads((RACINE / "exemples" / "dot_cake.json").read_text())
    assert donnees.regions("dot cake", 1)[0]["iso"] == "GB"
    with pytest.raises(ValueError):
        donnees.requete("DELETE FROM sujets")
