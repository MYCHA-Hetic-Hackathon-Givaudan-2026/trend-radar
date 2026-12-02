"""Tests hors ligne de Forecastro : .venv/bin/python -m pytest tests/test_forecastro.py"""
from pathlib import Path

import pytest

pytest.importorskip("aeon")
import pandas as pd
from sklearn.metrics import roc_auc_score

from forecastro.prediction import modele
from forecastro.prediction.t0 import analyser, fin_de_mois, trouver_t0

R = Path(__file__).resolve().parent.parent / "data" / "entrainement"


def test_t0_des_45_sujets():
    r = pd.read_csv(R / "base_train_sure_resume.csv", encoding="utf-8-sig")
    c = pd.read_csv(R / "base_train_sure_courbes.csv", encoding="utf-8-sig")
    for _, x in r.iterrows():
        g = c[c.mot_cle == x.mot_cle]
        mois, v = g.date.tolist(), g.web.fillna(0).tolist()
        # 6 sujets (regle_10_30) portent l'ancienne convention : T0 = 3e mois
        dec = 2 if x.regle_verdict == "regle_10_30" else 0
        assert x.T0_strict in [mois[i + dec] for i in trouver_t0(v)], x.mot_cle


def test_leave_one_out():
    _, X, y = modele.donnees()
    assert roc_auc_score(y, modele.leave_one_out(X, y)) > 0.95


def test_modele_sauvegarde():
    mots, X, y = modele.donnees()
    assert modele.charger().predire(X[mots.index("pink sauce"), 0])["label"] == "buzz"


def test_filtres_et_dates():
    assert fin_de_mois("2026-01", 2).isoformat() == "2026-03-31"
    assert fin_de_mois("2025-12", 2).isoformat() == "2026-02-28"
    mois = [f"{2010 + k // 12}-{k % 12 + 1:02d}" for k in range(60)]
    assert "ecarte" in analyser(list(zip(mois, [10] * 60)))
    assert "ecarte" in analyser(list(zip(mois, [30] * 50 + [100] * 10)))
    assert analyser(list(zip(mois, [2] * 50 + [100] * 10)))["t0"] == mois[50]
    assert "ecarte" in analyser(list(zip(mois, [0] * 60)))


def test_kpis():
    from datetime import datetime, timedelta, timezone

    from forecastro.veille import kpis
    now = datetime(2026, 11, 30, tzinfo=timezone.utc)

    def v(jours, vues, saves, texte="Banana bread latté"):
        return {"createTimeISO": (now - timedelta(days=jours)).isoformat(), "text": texte,
                "playCount": vues, "collectCount": saves}
    recentes, avant = [v(1, 600, 30)] + [v(2, 100, 5)] * 4, [v(10, 200, 2)] * 5
    S, m = "banana bread latte", []
    r = kpis.tiktok(recentes + avant + [v(1, 9999, 0, "autre chose")], S, now, 99, m)
    assert r["vues_nouvelles_videos_7j"] == 1000 and "variation" not in r and m  # trop peu de vidéos
    assert r["concentration"] == {"part_vues_top_video": 0.6}
    assert r["enregistrements"] == {"taux_enregistrement": 0.05}
    r = kpis.tiktok(recentes * 4 + avant * 4, S, now, 99, [])
    assert r["variation"] == 0 and r["enregistrements"]["variation_pts"] == 4.0
    r = kpis.tiktok(recentes + avant, S, now, 10, m)  # limite atteinte : pas de variation
    assert "variation" not in r and m
    with pytest.raises(kpis.NonCalculable):
        kpis.tiktok([], S, now, 10, [])
    assert kpis.date_de("Mon Nov 30 17:20:53 +0000 2026").hour == 17
    e = [{"a": "oui"}] * 3 + [{"a": "non"}] * 2 + [None]
    assert kpis.part(e, "a", "oui") == 0.6
    with pytest.raises(kpis.NonCalculable):
        kpis.part(e[:3], "a", "oui")
    assert kpis.vues_par_jour(100, (now - timedelta(days=10)).isoformat(), now) == 10
    reels = [{"timestamp": (now - timedelta(days=k)).isoformat()} for k in (5, 10, 20, 100, 400)]
    assert kpis.instagram(reels, now)["variation"] == 2.0
    vs = [{"date": (now - timedelta(days=d)).isoformat(), "vues": 100, "likes": l, "commentaires": 0}
          for d, l in [(10, 10)] * 5 + [(200, 5)] * 5]
    r = kpis.youtube({"videos": vs}, now, [])
    assert r == {"taux_engagement_6m": 0.1, "n": 5, "n_precedent": 5, "variation_pts": 5.0,
                 "valeur_avant": 0.05}
    j = [{"v": x, "partiel": False, "date": "d"} for x in (10, 10, 10, 20, 20, 20)]
    j += [{"v": 0, "partiel": True, "date": "d"}]
    assert kpis.trends_variation(j)["variation_3j"] == 1.0


def test_garde_fou(tmp_path):
    from forecastro.sources import apify
    r = apify.Releve("x y", tmp_path)
    r.runs, r.actualiser = [{"source": "a", "id": "1", "cout": 0.6}], lambda: 0.6
    with pytest.raises(apify.BudgetDepasse):
        r.lancer("b", "c/d", {}, 0.2)


def test_api(monkeypatch):
    import time

    from fastapi.testclient import TestClient

    from forecastro import api
    monkeypatch.setattr(api.pipeline, "executer", lambda *a, **k: {"sujet": a[0]})
    c = TestClient(api.app)
    assert c.get("/health").json()["status"] == "ok"
    assert c.post("/forecast", json={"mot_cle": "../x"}).status_code == 422
    r = c.post("/forecast", json={"mot_cle": "banana bread latte"})
    assert r.status_code == 202
    time.sleep(0.3)
    assert c.get(r.json()["suivi"]).json()["resultat"]["sujet"] == "banana bread latte"


def test_pannes_des_sources(monkeypatch, tmp_path):
    """Toutes les sources payantes en panne : le JSON sort quand même, sans valeur inventée."""
    import requests

    from forecastro.veille import collecte as P
    monkeypatch.setattr(P, "RELEVES", tmp_path / "releves")
    monkeypatch.setattr(P.apify, "BRUT", tmp_path / "brut")

    def panne(*a, **k):
        raise requests.ConnectionError("coupure")
    monkeypatch.setattr(P.apify, "_appel", panne)
    monkeypatch.setattr(P.youtube, "_get", panne)
    jour = [{"v": 10, "partiel": False, "date": "d"}] * 6
    m = []
    v, cout = P.relever("sujet test", {"jour": jour, "regions": []}, m, lambda _: None)
    assert list(v["kpis"]) == ["google_trends"] and v["kpis"]["google_trends"]["variation_3j"] == 0
    assert {"tiktok", "instagram", "youtube", "youtube_commentaires", "x"} <= {
        x["champ"] for x in m}
    assert cout == 0 and v["top_videos"] == []
    # sources indisponibles puis vides
    monkeypatch.setattr(P.apify.Releve, "lancer", lambda self, *a, **k: ([], self.horodatage))
    monkeypatch.setattr(P.youtube, "_get", lambda *a, **k: {"items": []})
    m.clear()
    v, _ = P.relever("sujet test", {"jour": jour, "regions": []}, m, lambda _: None)
    assert list(v["kpis"]) == ["google_trends"] and len(m) >= 5


def test_budget_standard():
    from forecastro.sources import apify
    from forecastro.veille.collecte import PRIX, VOLUMES
    for mode, maxi in (("standard", apify.RELEVE_MAX), ("large", apify.RELEVE_MAX_LARGE)):
        n = VOLUMES[mode]
        assert (n["tiktok"] * PRIX["tiktok"] + 0.001 + n["insta"] * PRIX["insta"]
                + 2 * n["x"] * PRIX["x"]) <= maxi


def test_prediction_et_veille_separees(monkeypatch, tmp_path):
    from contextlib import nullcontext
    from datetime import date, timedelta
    from types import SimpleNamespace

    from forecastro import pipeline as P
    monkeypatch.setattr(P, "SORTIES", tmp_path)
    monkeypatch.setattr(P, "ECARTES", tmp_path / "e" / "ecartes.json")
    appels = []
    faux = SimpleNamespace(
        mensuelle=lambda s: appels.append("mensuelle") or [
            (f"{2010 + k // 12}-{k % 12 + 1:02d}", 2 if k < 50 else 100) for k in range(60)],
        hebdo=lambda s, f: [{"v": k % 7} for k in range(156)],
        journaliere=lambda s: appels.append("jour") or [
            {"v": 10, "partiel": False, "date": str(date(2026, 1, 1) + timedelta(k))} for k in range(6)],
        regions=lambda s, p: [])
    monkeypatch.setattr(P, "Trends", lambda: nullcontext(faux))
    monkeypatch.setattr(P.llm, "qualifier", lambda s: {"categorie": "food", "marque": False})
    monkeypatch.setattr(P.collecte, "relever", lambda *a: (
        appels.append("veille") or {"kpis": {"tiktok": 1, "n": appels.count("veille")}}, 0.0))
    muet = lambda *_: None
    with pytest.raises(P.SansPrediction):
        P.veiller("mon sujet", muet)
    p = P.predire("Mon  sujet", log=muet)
    assert "veille" not in p and p["manquants"] == P.SANS_VEILLE and "veille" not in appels
    v1 = P.veiller("mon sujet", muet)
    v2 = P.veiller("mon sujet", muet)  # veille mise à jour, prédiction intacte et non recalculée
    assert v1["prediction"] == v2["prediction"] == p["prediction"]
    assert v2["veille"]["kpis"]["n"] == 2 and appels.count("mensuelle") == 1
    assert P.predire("mon sujet", log=muet) == v2 and appels.count("mensuelle") == 1
    r = P.predire("mon sujet", log=muet, refaire=True)  # la veille est gardée
    assert r["veille"] == v2["veille"] and appels.count("mensuelle") == 2
    assert appels.count("veille") == 2


def test_cycle(monkeypatch, tmp_path):
    from forecastro import cycle
    from forecastro import pipeline as P
    monkeypatch.setattr(P, "SORTIES", tmp_path / "s")
    monkeypatch.setattr(P, "ECARTES", tmp_path / "ecartes.json")
    monkeypatch.setattr(cycle, "CYCLES", tmp_path / "c")
    fait = []

    def predire(m, log=None, **k):
        fait.append(("pred", m))
        if m == "marque x":
            return P._ecarter(m, "marque")
        return P._ecrire({"sujet": m, "categorie": "food", "detecte_le": "2026-12-01",
                          "prediction": {"label": "buzz", "t0": "2026-01"}, "manquants": []})

    def veiller(m, log, mode):
        fait.append(("veille", m))
        if m == "casse":
            raise RuntimeError("panne")
    monkeypatch.setattr(P, "predire", predire)
    monkeypatch.setattr(P, "veiller", veiller)
    muet = lambda *_: None
    mots = ["Matcha  Latte", "matcha-latte", "marque x", "casse", "../x", "crème brûlée"]
    b = cycle.executer("lundi", mots, log=muet)
    assert [x["sujet"] for x in b["nouveaux"]] == ["matcha latte", "crème brûlée"]
    assert b["ecartes"][0]["sujet"] == "marque x" and not b["actualises"]
    assert {e["sujet"] for e in b["erreurs"]} == {"casse", "../x"}
    assert ("veille", "marque x") not in fait  # écarté : rien de payant
    assert b["base"].startswith("non configurée")  # sans DATABASE_URL, la base n'est pas touchée
    fait.clear()
    # lundi suivant : les connus ne sont pas re-prédits, même absents de la liste
    b = cycle.executer("lundi", ["matcha latte", "marque x"], log=muet)
    assert [x for x in fait if x[0] == "pred"] == [("pred", "marque x")]
    assert set(b["actualises"]) == {"matcha latte", "crème brûlée"}
    fait.clear()
    cycle.executer("jeudi", log=muet)
    assert {x[0] for x in fait} == {"veille"} and len(fait) == 3
    assert cycle.plan("lundi", ["neuf"])["nouveaux"] == ["neuf"]
    assert len(cycle.sujets()) == 3 and len(list((tmp_path / "c").iterdir())) >= 1


def test_veille_vide_garde_l_ancienne(monkeypatch, tmp_path):
    from contextlib import nullcontext
    from types import SimpleNamespace

    from forecastro import pipeline as P
    monkeypatch.setattr(P, "SORTIES", tmp_path)
    monkeypatch.setattr(P, "Trends", lambda: nullcontext(SimpleNamespace(
        journaliere=lambda s: [], regions=lambda s, p: [])))
    monkeypatch.setattr(P.collecte, "relever", lambda *a: ({"kpis": {"google_trends": {}}}, 0.0))
    base = {"sujet": "a b", "categorie": "food", "detecte_le": "d", "prediction": {},
            "veille": {"kpis": {"tiktok": 1}}, "manquants": []}
    P._ecrire(base)
    with pytest.raises(P.VeilleVide):
        P.veiller("a b", lambda *_: None)
    assert P._lire("a b") == base


def test_api_cycle(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    from forecastro import api
    monkeypatch.setattr(api.pipeline, "SORTIES", tmp_path)
    monkeypatch.setattr(api.pipeline, "ECARTES", tmp_path / "e.json")
    c = TestClient(api.app)
    r = c.post("/cycle/lundi", json={"mots": ["neuf"], "simulation": True})
    assert r.status_code == 200 and r.json()["nouveaux"] == ["neuf"]
    assert c.post("/cycle/jeudi", json={"simulation": True}).json()["a_actualiser"] == []
    assert c.get("/sujets").json() == [] and c.get("/ecartes").json() == []


def test_interface():
    from fastapi.testclient import TestClient

    from forecastro import api
    c = TestClient(api.app)
    assert "Forecastro" in c.get("/ui/").text
    for f in ("d3.min.js", "topojson-client.min.js", "monde-110m.json", "monde-50m.json", "iso.json"):
        assert c.get(f"/ui/vendor/{f}").status_code == 200


def test_groq_patient(monkeypatch):
    from types import SimpleNamespace as N

    from forecastro.sources import llm
    rep = [N(status_code=429, headers={"retry-after": "30"})] * 6 + [N(
        status_code=200, headers={}, json=lambda: {"choices": [{"message": {"content": "{}"}}]})]
    pauses = []
    monkeypatch.setenv("GROQ_API_KEY", "x")
    monkeypatch.setattr(llm.requests, "post", lambda *a, **k: rep.pop(0))
    monkeypatch.setattr(llm.time, "sleep", pauses.append)
    assert llm._json("a", "b") == {} and pauses == [31] * 6
    monkeypatch.setattr(llm.requests, "post", lambda *a, **k: N(status_code=500, headers={}))
    with pytest.raises(llm.LLMEchec):
        llm._json("a", "b")
    def coupure(*a, **k):
        raise llm.requests.ConnectionError("coupure")
    monkeypatch.setattr(llm.requests, "post", coupure)
    pauses.clear()
    with pytest.raises(llm.LLMEchec):
        llm._json("a", "b")
    assert len(pauses) == llm.ATTENTE_MAX // 30
