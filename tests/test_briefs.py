"""Briefs (Data 2) : sans base ni LLM réels. La base et Groq sont remplacés par des faux,
remplis avec les chiffres réels de exemples/dot_cake.json."""
import json
from datetime import date
from decimal import Decimal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from forecastro import donnees
from forecastro.briefs import generation
from forecastro.briefs.publics import PUBLICS
from forecastro.briefs.routes import router
from forecastro.ia import llm
from forecastro.ia.verification import non_justifies

SUJET = {"mot": "dot cake", "categorie": "food", "suivi": True, "label": "buzz",
         "score": Decimal("0.147"), "verdict_serre": True, "t0": date(2026, 5, 1),
         "predit_le": "2026-12-01T10:00:00+00:00", "derniere_veille": date(2026, 12, 1)}
# Lignes de « v_kpis JOIN indicateurs » : « attention » = texte de l'API (commun à toute la source,
# il parle de la comparaison des 2 périodes) ; « limites » = réserve propre à l'indicateur (schema.sql).
ATTENTION_TIKTOK = ("les vues sont celles du jour du relevé : les vidéos plus anciennes ont eu plus de "
                    "temps pour en faire, la variation des vues est donc tirée vers le bas.")
ATTENTION_COMMENTAIRES = "les deux groupes ne viennent pas forcément des mêmes vidéos. Classement fait par un LLM."
KPIS = [
    {"source": "tiktok", "indicateur": "part_vues_top_video", "libelle": "Part des vues de la vidéo n°1",
     "unite": "part", "valeur": Decimal("0.6391"), "n": 25, "attention": ATTENTION_TIKTOK,
     "limites": "Élevé = une seule vidéo porte le sujet.", "releve_le": date(2026, 12, 1)},
    {"source": "youtube_commentaires", "indicateur": "part_positifs_6m",
     "libelle": "Part de commentaires positifs", "unite": "part", "valeur": Decimal("0.08"),
     "valeur_avant": Decimal("0.175"), "variation_pts": Decimal("-9.5"), "n": 100, "n_precedent": 97,
     "comparaison": "commentaires des 6 derniers mois, contre les 6 mois d'avant",
     "attention": ATTENTION_COMMENTAIRES,
     "limites": "Commentaires YouTube classés par un LLM, au plus 100 par période.",
     "releve_le": date(2026, 12, 1)},
    {"source": "google_trends", "indicateur": "interet_moyen_3j", "libelle": "Intérêt Google sur 3 jours",
     "unite": "indice", "valeur": Decimal("34"), "valeur_avant": Decimal("38.3"), "variation": Decimal("-0.113"),
     # pas de texte de l'API : v_kpis renvoie alors indicateurs.limites dans « attention »
     "attention": "Sur 100, relatif à la période ; 3 jours seulement, donc très court.",
     "limites": "Sur 100, relatif à la période ; 3 jours seulement, donc très court.",
     "releve_le": date(2026, 12, 1)},
]
REGIONS = [{"pays": "United Kingdom", "iso": "GB", "interet": 100, "rang": 1}]
CONTENUS = [{"plateforme": "instagram", "type": "reel", "titre": None, "texte": "dot cake trend @…",
             "url": "https://www.instagram.com/p/DZFMFG4suNp/", "publie_le": date(2026, 6, 2),
             "vues": 40059949, "likes": None}]


class FauxBase:
    def __init__(self, sujets=(SUJET,), ecartes=()):
        self.sujets, self.ecartes, self.appels = list(sujets), list(ecartes), []

    def __call__(self, sql, params=None, astra=True, lignes_max=200):
        assert astra is False, "les briefs lisent avec DATABASE_URL (astra=False)"
        self.appels.append(sql)
        if "FROM v_sujets" in sql:
            return self.sujets
        if "FROM ecartes" in sql:
            return self.ecartes
        if "FROM v_kpis" in sql:
            return KPIS
        if "FROM v_regions" in sql:
            return REGIONS
        if "FROM v_contenus" in sql:
            return CONTENUS
        if "FROM v_commentaires" in sql:
            return [{"texte": "trop sucré"}] if params[1] == "negatif" else [{"texte": "trop beau"}]
        if "FROM v_manquants" in sql:
            return [{"champ": "tiktok.variation", "raison": "25 et 17 vidéos par période, minimum 20"}]
        raise AssertionError(f"requête inattendue : {sql}")


class FauxLLM:
    """Renvoie les réponses prévues, une par appel, et garde les messages reçus."""
    def __init__(self, *reponses):
        self.reponses, self.recus = list(reponses), []

    def __call__(self, messages, **kw):
        assert kw.get("json_attendu") is True
        self.recus.append(messages)
        r = self.reponses.pop(0)
        if isinstance(r, Exception):
            raise r
        return {"content": r if isinstance(r, str) else json.dumps(r, ensure_ascii=False)}


def reponse(public, **remplace):
    """Brief valide : chaque nombre est recopié des faits."""
    base = {
        "managers": {"synthese": ["Buzz : l'intérêt devrait retomber ; décollage en 2026-05."],
                     "chiffres": ["63,9 % des vues TikTok viennent d'une seule vidéo (n = 25)."],
                     "risques": ["Verdict serré : buzz ou tendance restent possibles."],
                     "decision": ["Tester une action courte, sans investissement long."]},
        "commerciaux": {"message": ["Un sujet visuel qui circule vite."],
                        "marches": ["Le Royaume-Uni en tête (100 sur 100)."],
                        "preuves": ["Un Reel Instagram à 40 059 949 vues."],
                        "vigilance": ["Ne pas promettre que l'intérêt va durer."]},
        "creatifs": {"univers": ["Des gâteaux à pois très graphiques."],
                     "ressenti": ["8 % de commentaires positifs (n = 100), −9,5 points."],
                     "formats": ["Les Reels Instagram portent le sujet."],
                     "pistes": ["Jouer sur les motifs à pois en pas-à-pas."]},
    }[public]
    return {"sections": {**base, **remplace}}


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(generation, "CACHE", tmp_path / "briefs")
    monkeypatch.setattr(donnees, "requete", FauxBase())
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def faux_llm(monkeypatch, *reponses):
    f = FauxLLM(*reponses)
    monkeypatch.setattr(llm, "discuter", f)
    return f


# ── Lecture des faits ─────────────────────────────────────
def test_lecture_kpi_et_verification():
    assert generation.lisible({"unite": "part", "valeur": 0.6391, "n": 25}) == "63,9 %, n = 25"
    k = {"unite": "part", "valeur": 0.08, "valeur_avant": 0.175, "variation_pts": -9.5, "n": 100, "n_precedent": 97}
    assert generation.lisible(k) == "8 %, n = 100"                      # valeur actuelle seule
    assert generation.lisible_evolution(k) == "−9,5 points, avant : 17,5 %, n avant = 97"
    g = {"unite": "indice", "valeur": 34.0, "valeur_avant": 38.3, "variation": -0.113}
    assert generation.lisible(g) == "34 sur 100"
    assert generation.lisible_evolution(g) == "−11,3 %, avant : 38,3 sur 100"
    assert generation.lisible_evolution({"unite": "part", "valeur": 0.6391, "n": 25}) == ""
    # ce que lisible() et lisible_evolution() écrivent est accepté tel quel par le vérificateur commun
    faits = [{"kpis": [generation.mettre_en_forme_kpi(dict(k)), generation.mettre_en_forme_kpi(dict(g))]}]
    assert non_justifies("8 %, n = 100 ; −9,5 points, avant : 17,5 %, n avant = 97 ; "
                         "34 sur 100 ; −11,3 %, avant : 38,3 sur 100", faits) == []


def test_reserve_propre_a_chaque_kpi(monkeypatch):
    """La réserve d'un KPI est sa limite (table indicateurs). Le texte « attention » de l'API, qui
    parle de la comparaison de deux périodes, n'accompagne que l'évolution, jamais la valeur seule."""
    monkeypatch.setattr(donnees, "requete", FauxBase())
    k = {x["indicateur"]: x for x in generation.collecter("dot cake")["kpis"]}

    top = k["part_vues_top_video"]                       # valeur seule, pas de période d'avant
    assert top["reserve"] == "Élevé = une seule vidéo porte le sujet."
    assert "evolution" not in top and "attention" not in top
    assert ATTENTION_TIKTOK not in json.dumps(top, ensure_ascii=False)

    pos = k["part_positifs_6m"]                          # avec évolution
    assert pos["reserve"] == "Commentaires YouTube classés par un LLM, au plus 100 par période."
    assert pos["lecture"] == "8 %, n = 100" and "attention" not in pos
    assert pos["evolution"] == {"lecture": "−9,5 points, avant : 17,5 %, n avant = 97",
                                "periodes": "commentaires des 6 derniers mois, contre les 6 mois d'avant",
                                "reserve": ATTENTION_COMMENTAIRES}

    gt = k["interet_moyen_3j"]                           # pas de texte de l'API : pas de doublon
    assert gt["reserve"] == "Sur 100, relatif à la période ; 3 jours seulement, donc très court."
    assert "reserve" not in gt["evolution"]


def test_nom_technique_retire():
    brut = {"synthese": ["Le verdict est incertain (verdict_serre vrai).", "Décollage en mai 2026 (t0)."]}
    pts = generation._mettre_en_forme(brut, "managers")[0]["points"]
    assert pts == ["Le verdict est incertain.", "Décollage en mai 2026 (t0)."]


def test_manquants_et_mois_lisibles():
    assert generation.mois_lisible("2026-05-01") == "mai 2026" and generation.mois_lisible(None) is None
    m = generation.manquant_lisible({"champ": "tiktok.concentration.variation_pts", "raison": "17 contenus"})
    assert m == {"donnee": "l'évolution de la part de la vidéo TikTok la plus vue", "raison": "17 contenus"}
    assert generation.manquant_lisible({"champ": "instagram.autre", "raison": "x"})["donnee"] == "une donnée Instagram"


def test_consigne_explique_reserve_et_evolution():
    c = generation._consigne("managers")
    assert "« reserve » de CET indicateur" in c and "« evolution »" in c
    assert "Si tu ne cites que la valeur actuelle, n'utilise rien de ce bloc" in c


def test_collecter_ne_lit_que_les_vues_et_ecartes(monkeypatch):
    base = FauxBase()
    monkeypatch.setattr(donnees, "requete", base)
    f = generation.collecter("Dot-Cake")
    assert f["sujet"] == "dot cake" and f["prediction"]["t0"] == "2026-05-01"
    assert f["prediction"]["decollage"] == "mai 2026"
    assert all("champ" not in m and m["donnee"] for m in f["manquants"])  # pas de nom technique
    assert f["kpis"][0]["lecture"] == "63,9 %, n = 25"
    assert all(" v_" in s or "FROM ecartes" in s for s in base.appels)
    json.dumps(f)   # tout est sérialisable (Decimal et dates convertis)


# ── Route ─────────────────────────────────────────────────
@pytest.mark.parametrize("public", ["managers", "commerciaux", "creatifs"])
def test_brief_par_public(client, monkeypatch, public):
    f = faux_llm(monkeypatch, reponse(public))
    r = client.post("/brief", json={"mot_cle": "dot cake", "public": public})
    assert r.status_code == 200, r.text
    b = r.json()
    assert set(b) == {"sujet", "public", "sections", "sources", "genere_le", "verifie", "avertissements"}
    assert [s["titre"] for s in b["sections"]] == [t for _, t, _ in PUBLICS[public]["sections"]]
    assert b["verifie"] is True and len(f.recus) == 1
    assert any(s["type"] == "kpi" for s in b["sources"])
    assert any("Verdict serré" in a for a in b["avertissements"])
    # le LLM ne reçoit que les faits du sujet
    faits = json.loads(f.recus[0][1]["content"])
    assert set(faits) == {"sujet", "categorie", "prediction", "derniere_veille", "kpis", "regions",
                          "contenus", "commentaires", "manquants"}


def test_nombre_invente_corrige_au_2e_essai(client, monkeypatch):
    f = faux_llm(monkeypatch,
                 reponse("managers", chiffres=["92 % des vues viennent d'une vidéo."]),
                 reponse("managers"))
    b = client.post("/brief", json={"mot_cle": "dot cake", "public": "managers"}).json()
    assert len(f.recus) == 2 and "92 %" in f.recus[1][-1]["content"]
    assert b["verifie"] is True
    assert "63,9 %" in b["sections"][1]["points"][0]


def test_nombre_invente_retire_si_le_llm_insiste(client, monkeypatch):
    faux = reponse("managers", chiffres=["92 % des vues viennent d'une vidéo.", "Score de 0,15."])
    faux_llm(monkeypatch, faux, faux)
    b = client.post("/brief", json={"mot_cle": "dot cake", "public": "managers"}).json()
    texte = json.dumps(b["sections"], ensure_ascii=False)
    assert "92 %" not in texte and "0,15" in texte      # 0,15 = arrondi du score 0.147 : justifié
    assert b["verifie"] is True
    assert any("92 %" in a for a in b["avertissements"])


def test_section_vide_apres_retrait(client, monkeypatch):
    faux = reponse("managers", chiffres=["Hausse de 300 %."])
    faux_llm(monkeypatch, faux, faux)
    b = client.post("/brief", json={"mot_cle": "dot cake", "public": "managers"}).json()
    assert b["sections"][1]["points"] == ["Pas assez de données vérifiées pour cette section."]


def test_pseudo_retire(client, monkeypatch):
    faux_llm(monkeypatch, reponse("creatifs", univers=["Comme le dit @chef_cake, c'est joli.", "Des pois."]))
    b = client.post("/brief", json={"mot_cle": "dot cake", "public": "creatifs"}).json()
    assert b["sections"][0]["points"] == ["Des pois."]


def test_cache_puis_refaire(client, monkeypatch):
    f = faux_llm(monkeypatch, reponse("managers"), reponse("managers"))
    client.post("/brief", json={"mot_cle": "dot cake", "public": "managers"})
    client.post("/brief", json={"mot_cle": "Dot-Cake", "public": "managers"})
    assert len(f.recus) == 1                             # 2e demande : cache, pas de LLM
    client.post("/brief", json={"mot_cle": "dot cake", "public": "managers", "refaire": True})
    assert len(f.recus) == 2


# ── Erreurs ───────────────────────────────────────────────
def test_publics_plus_tard_et_inconnu(client):
    r = client.post("/brief", json={"mot_cle": "dot cake", "public": "supply"})
    assert r.status_code == 501 and "Bientôt" in r.json()["detail"]
    assert client.post("/brief", json={"mot_cle": "dot cake", "public": "laboratoires"}).status_code == 501
    assert client.post("/brief", json={"mot_cle": "dot cake", "public": "rh"}).status_code == 422


def test_sujet_absent_ou_ecarte(client, monkeypatch):
    monkeypatch.setattr(donnees, "requete", FauxBase(sujets=()))
    r = client.post("/brief", json={"mot_cle": "inconnu", "public": "managers"})
    assert r.status_code == 404 and "pas dans la base" in r.json()["detail"]
    monkeypatch.setattr(donnees, "requete", FauxBase(sujets=(), ecartes=[{"raison": "nom de marque"}]))
    r = client.post("/brief", json={"mot_cle": "red bull", "public": "managers"})
    assert r.status_code == 404 and "nom de marque" in r.json()["detail"]


def test_llm_ou_base_indisponible(client, monkeypatch):
    faux_llm(monkeypatch, llm.LLMIndisponible("LLM saturé, réessayez dans une minute"))
    r = client.post("/brief", json={"mot_cle": "dot cake", "public": "managers"})
    assert r.status_code == 503 and "saturé" in r.json()["detail"]

    def base_ko(*a, **k):
        raise donnees.BaseIndisponible("DATABASE_URL absente du .env")
    monkeypatch.setattr(donnees, "requete", base_ko)
    r = client.post("/brief", json={"mot_cle": "dot cake", "public": "managers"})
    assert r.status_code == 503 and "DATABASE_URL" in r.json()["detail"]


def test_reponse_illisible(client, monkeypatch):
    faux_llm(monkeypatch, "pas du json", "toujours pas")
    r = client.post("/brief", json={"mot_cle": "dot cake", "public": "managers"})
    assert r.status_code == 503
