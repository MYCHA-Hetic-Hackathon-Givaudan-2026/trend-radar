"""
Tests HORS LIGNE (aucun appel Apify, Groq, Wikipédia ni Forecastro).

    python -m unittest discover -s tests -v      (depuis food-trend-watch/)

Toute connexion réseau est bloquée pendant les tests (socket.connect remplacé) : un test qui
essaierait d'appeler un service échouerait. Chaque test travaille dans un dossier temporaire.
"""
import json
import os
import shutil
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

import analyze  # noqa: E402
import collect  # noqa: E402
import common  # noqa: E402
import config  # noqa: E402
import enrich  # noqa: E402
import lundi  # noqa: E402


# ── Garde-fou : aucun réseau ──────────────────────────────
class NetworkBlocked(RuntimeError):
    pass


def _no_network(*a, **k):
    raise NetworkBlocked("appel réseau interdit pendant les tests")


def setUpModule():
    global _patches
    _patches = [mock.patch.object(socket.socket, "connect", _no_network),
                mock.patch.object(socket, "create_connection", _no_network),
                mock.patch.object(socket, "getaddrinfo", _no_network)]
    for p in _patches:
        p.start()


def tearDownModule():
    for p in _patches:
        p.stop()


# ── Outils ────────────────────────────────────────────────
class TempProject(unittest.TestCase):
    """Dossier temporaire avec data/raw, data/processed, data/output ; on s'y place."""
    def setUp(self):
        self.old_cwd = os.getcwd()
        self.tmp = tempfile.mkdtemp(prefix="ftw-test-")
        os.chdir(self.tmp)
        for d in ("data/raw", "data/processed", "data/output"):
            Path(d).mkdir(parents=True)
        shutil.copy(HERE / "prompt.txt", "prompt.txt")
        self.cfg = mock.patch.multiple(config, LLM_PAUSE_SECONDS=0, LLM_RETRY_SECONDS=0,
                                       LLM_MAX_ATTEMPTS=2)
        self.cfg.start()
        self.sleep = mock.patch("time.sleep", lambda s: None)
        self.sleep.start()

    def tearDown(self):
        self.sleep.stop()
        self.cfg.stop()
        os.chdir(self.old_cwd)
        shutil.rmtree(self.tmp, ignore_errors=True)

    @staticmethod
    def write(path, data):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    @staticmethod
    def read(path):
        return json.loads(Path(path).read_text(encoding="utf-8"))


RECORDS = [
    {"id": 1, "source": "tiktok", "text": "viral cloud cake so fluffy #cloudcake", "date": None, "url": "u1"},
    {"id": 2, "source": "instagram", "text": "the trending cloud cake has landed", "date": None, "url": "u2"},
    {"id": 3, "source": "news_rss", "text": "SMUGAR is tipped to be the next big food trend", "date": None, "url": "u3"},
    {"id": 4, "source": "news_rss", "text": "Experts predict Brits will go crazy for smugar", "date": None, "url": "u4"},
    {"id": 5, "source": "tiktok", "text": "Red Bull gives you wings but ICE Pink Mojito", "date": None, "url": "u5"},
    {"id": 6, "source": "news_rss", "text": "Carrot noodles recipe", "date": None, "url": "u6"},
]


class Msg:
    def __init__(self, content):
        self.message = type("M", (), {"content": content})()


class FakeGroq:
    """Faux client Groq : répond selon le type d'appel (extraction, fusion, description)."""
    def __init__(self, extract=None, merge=None, ground=None, summary=None, fail=()):
        self.calls = []
        self.answers = {"extract": extract, "merge": merge, "ground": ground, "summary": summary}
        self.fail = set(fail)
        self.chat = type("C", (), {"completions": self})()

    @staticmethod
    def kind(system):
        if system.startswith("Tu fusionnes"):
            return "merge"
        if system.startswith("Tu décris"):
            return "ground"
        if system.startswith("Tu résumes") or system.startswith("Liste les noms"):
            return "summary"
        return "extract"

    def create(self, **kw):
        k = self.kind(kw["messages"][0]["content"])
        self.calls.append(k)
        if k in self.fail or "all" in self.fail:
            raise RuntimeError(f"panne simulée ({k})")
        a = self.answers[k]
        a = a(kw) if callable(a) else a
        return type("R", (), {"choices": [Msg(json.dumps(a if a is not None else {"trends": []}))]})()


EXTRACT = {"trends": [
    {"name": "Cloud Cake", "category": "food", "description": "Gâteau très léger, viral sur TikTok.",
     "google_trends_keywords": ["cloud cake"], "evidence_ids": [1, 2], "nouveaute": "nouveau",
     "reason": "Cité sur TikTok et Instagram."},
    {"name": "Smugar", "category": "food", "description": "Snack fumé-sucré, très partagé sur TikTok.",
     "google_trends_keywords": ["smugar"], "evidence_ids": [3, 4], "nouveaute": "nouveau",
     "reason": "Très partagé sur TikTok selon la presse."},
]}
MERGE = {"trends": [
    {**EXTRACT["trends"][0], "merged_from": [0]},
    {**EXTRACT["trends"][1], "merged_from": [1]},
]}


# ── 1. Deux lundis de suite ───────────────────────────────
class TestWeekly(TempProject):
    def test_deux_lundis_de_suite(self):
        self.write("data/raw/tiktok_raw.json", ["semaine 0"])
        self.write("data/raw/news_rss_raw.json", ["semaine 0"])

        def lundi1(args):
            self.write("data/raw/tiktok_raw.json", ["semaine 1"])
            self.write("data/raw/news_rss_raw.json", ["semaine 1"])

        def lundi2_tiktok_en_echec(args):   # TikTok échoue : aucun fichier écrit
            self.write("data/raw/news_rss_raw.json", ["semaine 2"])

        collect.weekly("2026-12-07", collect=lundi1)
        self.assertEqual(self.read("data/raw/archive/2026-12-07/tiktok_raw.json"), ["semaine 0"])
        self.assertEqual(self.read("data/raw/tiktok_raw.json"), ["semaine 1"])

        collect.weekly("2026-12-14", collect=lundi2_tiktok_en_echec)
        self.assertEqual(self.read("data/raw/archive/2026-12-14/tiktok_raw.json"), ["semaine 1"])
        self.assertEqual(self.read("data/raw/news_rss_raw.json"), ["semaine 2"])
        # la source en échec n'a PAS de fichier : l'ancien n'est pas repris comme nouveau
        self.assertFalse(Path("data/raw/tiktok_raw.json").exists())

    def test_meme_jour_deux_fois(self):
        self.write("data/raw/news_rss_raw.json", ["a"])
        collect.weekly("2026-12-07", collect=lambda a: self.write("data/raw/news_rss_raw.json", ["b"]))
        collect.weekly("2026-12-07", collect=lambda a: None)
        self.assertEqual(self.read("data/raw/archive/2026-12-07/news_rss_raw.json"), ["a"])
        self.assertEqual(self.read("data/raw/archive/2026-12-07-2/news_rss_raw.json"), ["b"])

    def test_archive_ignoree_par_git(self):
        gi = (HERE / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("data/raw/archive/", gi)
        self.assertIn("data/raw/*.jsonl", gi)


# ── 2. Budget mensuel et journal ──────────────────────────
class TestBudget(TempProject):
    def journal(self, *entries):
        for e in entries:
            collect.journal_append(e)

    def test_seul_le_mois_courant_compte(self):
        from datetime import datetime, timezone
        self.journal({"date": "2026-11-30T13:35:00+00:00", "run_id": "nov1", "cost_usd": 0.9},
                     {"date": "2026-12-07T08:00:00+00:00", "run_id": "dec1", "cost_usd": 0.10},
                     {"date": "2026-12-07T08:00:00+00:00", "run_id": "dec1", "cost_usd": 0.20},
                     {"date": "2026-12-07T09:00:00+00:00", "run_id": "dec2", "cost_usd": 0.05},
                     {"date": "2026-12-07T09:30:00+00:00", "run_id": None, "cost_usd": None,
                      "max_charge_usd": 0.25})
        dec = datetime(2026, 12, 15, tzinfo=timezone.utc)
        # dec1 compté une fois (dernière valeur), coût inconnu → plafond par prudence
        self.assertAlmostEqual(collect.spent_this_month(None, dec), 0.20 + 0.05 + 0.25)
        jan = datetime(2027, 1, 2, tzinfo=timezone.utc)
        self.assertEqual(collect.spent_this_month(None, jan), 0.0)   # nouveau mois : remis à zéro

    def test_source_sautee_si_budget_depasse(self):
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self.journal({"date": now, "run_id": "r1", "cost_usd": 2.80})
        client = mock.Mock()
        with mock.patch.object(config, "MONTHLY_BUDGET_USD", 3.0):
            collect.collect_actor(client, "jeton", "tiktok", get=lambda t, p: {})   # plafond 0,50 $
        client.actor.assert_not_called()

    def test_execution_echouee_journalisee(self):
        client = mock.Mock()
        client.actor.return_value.call.side_effect = RuntimeError("timeout réseau")
        runs = {"items": [{"id": "runKO", "status": "FAILED", "usageTotalUsd": 0.03,
                           "startedAt": "2999-01-01T00:00:00Z"}]}
        get = lambda t, p: runs if "/runs?" in p else {"usageTotalUsd": 0.03}
        with self.assertRaises(RuntimeError):
            collect.collect_actor(client, "jeton", "twitter", get=get)
        j = collect.read_journal()
        self.assertEqual(j[-1]["run_id"], "runKO")
        self.assertEqual(j[-1]["status"], "FAILED")
        self.assertEqual(j[-1]["cost_usd"], 0.03)

    def test_execution_reussie_journalisee(self):
        client = mock.Mock()
        client.actor.return_value.call.return_value = {"id": "runOK", "status": "SUCCEEDED",
                                                       "defaultDatasetId": "ds"}
        client.dataset.return_value.iterate_items.return_value = iter([{"a": 1}, {"a": 2}])
        collect.collect_actor(client, "jeton", "instagram", get=lambda t, p: {"usageTotalUsd": 0.057})
        j = collect.read_journal()
        self.assertEqual((j[-1]["run_id"], j[-1]["cost_usd"], j[-1]["items"]), ("runOK", 0.057, 2))
        self.assertEqual(len(self.read("data/raw/instagram_raw.json")), 2)


# ── 3. Panne du LLM ───────────────────────────────────────
class TestPanneLLM(TempProject):
    def setUp(self):
        super().setUp()
        self.write("data/processed/normalized_data.json", RECORDS)
        self.old = {}
        for name in ("trends.json", "watchlist.json", "candidates_for_part2.json",
                     "cycle_lundi.json", "trends_rejected.json"):
            p = Path("data/output") / name
            p.write_text(f'["ANCIEN {name}"]', encoding="utf-8")
            self.old[p] = p.read_bytes()

    def assert_unchanged(self):
        for p, b in self.old.items():
            self.assertEqual(p.read_bytes(), b, f"{p} a été modifié")

    def test_panne_a_la_fusion_garde_les_anciens_fichiers(self):
        fake = FakeGroq(extract=EXTRACT, fail={"merge"})
        self.assertEqual(analyze.main([], client=fake), 2)
        self.assert_unchanged()
        rep = self.read("data/output/analyze_report.json")
        self.assertEqual(rep["statut"], "panne")
        self.assertIn("fusion", rep["erreur"])
        self.assertFalse(list(Path("data/output").glob("*.tmp")))

    def test_tous_les_lots_en_panne(self):
        fake = FakeGroq(fail={"all"})
        self.assertEqual(analyze.main([], client=fake), 2)
        self.assert_unchanged()

    def test_aucune_tendance_n_est_pas_une_panne(self):
        fake = FakeGroq(extract={"trends": []})
        rep = analyze.run([], client=fake, online=False)
        self.assertEqual(rep["statut"], "ok")
        self.assertEqual(self.read("data/output/trends.json"), [])
        self.assertEqual(self.read("data/output/cycle_lundi.json"), {"mots": []})

    def test_lot_en_echec_compte_dans_le_rapport(self):
        n = {"i": 0}

        def extract(kw):   # le 1er appel d'extraction échoue (2 essais), les suivants réussissent
            n["i"] += 1
            if n["i"] <= 2:
                raise RuntimeError("panne simulée")
            return EXTRACT
        fake = FakeGroq(extract=extract, merge=MERGE,
                        ground={"description": "Snack fumé et sucré.", "reason": "Annoncé par la presse."})
        with mock.patch.object(config, "LLM_BATCH_INPUT_TOKENS", 40):   # ≈ 1 publication par lot
            rep = analyze.run([], client=fake, online=False)
        self.assertEqual(rep["statut"], "ok")
        self.assertEqual(rep["lots_echoues"], 1)
        self.assertEqual(self.read("data/output/analyze_report.json")["lots_echoues"], 1)


# ── 5. Marques ────────────────────────────────────────────
class TestMarques(unittest.TestCase):
    CAS = [
        ("Red Bull Pink Mojito", ["red bull pink mojito"], ""),
        ("Coca‑Cola Hemp Flavor", ["coca‑cola hemp"], ""),
        ("Alani Winter Wonderland", ["alani winter wonderland"], ""),
        ("Flamin’ Hot Fritos", ["flamin hot fritos"], ""),
        ("Home Alone Meal", ["home alone meal"], "Menu de fête de McDonald's"),
        ("Panda Express Rangoon Nachos", ["rangoon nachos"], ""),
    ]

    def test_marques_ecartees(self):
        for name, kws, desc in self.CAS:
            r = analyze.exclusion({"name": name, "google_trends_keywords": kws,
                                   "description": desc, "nouveaute": "nouveau"})
            self.assertTrue(r and r.startswith("marque"), f"{name} → {r}")

    def test_marque_dans_la_description_ne_suffit_pas(self):
        for name, kw, desc in (("Banana Bread Latte", "banana bread latte", "Inspiré de la version Starbucks"),
                               ("Dot Cake", "dot cake", "Vendu chez Costco")):
            self.assertIsNone(analyze.exclusion({"name": name, "google_trends_keywords": [kw],
                                                 "description": desc, "nouveaute": "nouveau"}))

    def test_classement_marque_du_llm(self):
        r = analyze.exclusion({"name": "Mystery Drink", "google_trends_keywords": ["mystery drink"],
                               "nouveaute": "marque", "exclusion_reason": "édition limitée"})
        self.assertEqual(r, "marque : édition limitée")
        r = analyze.exclusion({"name": "X", "google_trends_keywords": ["x drink"],
                               "nouveaute": "marque_seule"})   # ancien nom de catégorie
        self.assertTrue(r.startswith("marque"))

    def test_sujet_generique_garde(self):
        for name, kw in (("Cloud Cake", "cloud cake"), ("Smugar", "smugar"),
                         ("Carrot Button Noodles", "carrot button noodles")):
            self.assertIsNone(analyze.exclusion({"name": name, "google_trends_keywords": [kw],
                                                 "nouveaute": "nouveau"}))


# ── 7. Mots-clés et tiret spécial ─────────────────────────
class TestMotsCles(unittest.TestCase):
    def test_tiret_et_apostrophe(self):
        self.assertEqual(common.normalize_keyword("Coca‑Cola  Hemp"), "coca-cola hemp")
        self.assertEqual(common.normalize_keyword("Texture‐Maxxing"), "texture-maxxing")
        self.assertEqual(common.normalize_keyword("Flamin’ Hot"), "flamin' hot")
        self.assertIsNone(common.keyword_problem("coca-cola hemp"))
        self.assertIsNotNone(common.keyword_problem("coca‑cola hemp"))   # non normalisé

    def test_regle_forecastro(self):
        self.assertIsNone(common.keyword_problem("crème brûlée latte"))       # accents admis
        self.assertIsNotNone(common.keyword_problem("#cloudcake"))
        self.assertIsNotNone(common.keyword_problem("a b c d e"))             # 5 mots
        self.assertIsNotNone(common.keyword_problem("x"))                     # trop court

    def test_sujet_ecarte_si_mot_cle_inutilisable(self):
        r = analyze.exclusion({"name": "Cake emoji", "google_trends_keywords": ["🍰 cake"],
                               "nouveaute": "nouveau"})
        self.assertTrue(r.startswith("mot-clé inutilisable"), r)

    def test_slug_identique_a_forecastro(self):
        self.assertEqual(common.slug("Banana-Bread  Latte"), common.slug("banana bread latte"))
        self.assertEqual(common.slug("Crème Brûlée"), "creme_brulee")


# ── 6 et 9. Signal minimal et cycle_lundi.json ────────────
class TestCandidatsEtCycle(TempProject):
    def trend(self, name, kw, sources, mentions, status):
        return {"name": name, "category": "food", "description": "", "google_trends_keywords": [kw],
                "youtube_keywords": [kw], "sources": sources, "source_count": len(sources),
                "mention_count": mentions, "evidence_ids": list(range(mentions)),
                "evidence_urls": [], "reason": "", "status": status, "detected_at": "x"}

    def test_signal_minimal_et_mots(self):
        self.write("data/output/trends.json",
                   [self.trend("Cloud Cake", "cloud cake", ["instagram", "tiktok"], 9, "pending_google_trends")])
        self.write("data/output/watchlist.json", [
            self.trend("Smugar", "smugar", ["news_rss"], 3, "watch_single_source"),
            self.trend("Cloud-Cake bis", "Cloud-Cake", ["news_rss"], 2, "watch_single_source"),  # doublon
            self.trend("Carrot Noodles", "carrot noodles", ["tiktok"], 1, "watch_single_source"),
        ])
        cands = analyze.build_candidates()
        self.assertEqual([c["name"] for c in cands], ["Cloud Cake", "Smugar", "Cloud-Cake bis"])
        self.assertEqual(set(cands[0]), set(self.read("data/output/trends.json")[0]))   # même format
        self.assertEqual(self.read("data/output/watchlist.json")[2]["name"], "Carrot Noodles")
        cyc = self.read("data/output/cycle_lundi.json")
        self.assertEqual(cyc, {"mots": ["cloud cake", "smugar"]})   # format exact, doublon retiré

    def test_plafond_de_mots(self):
        self.write("data/output/trends.json", [])
        self.write("data/output/watchlist.json",
                   [self.trend(f"Food {i}", f"food {i}", ["news_rss"], 2, "watch_single_source")
                    for i in range(10)])
        analyze.build_candidates()
        self.assertEqual(len(self.read("data/output/cycle_lundi.json")["mots"]), config.LUNDI_MAX_MOTS)


# ── 8. Description et reason appuyées sur les preuves ────
class TestPlateformes(unittest.TestCase):
    def test_smugar_sans_tiktok(self):
        txt = "Snack fumé-sucré, très partagé sur TikTok. La presse le cite comme tendance 2027."
        self.assertEqual(analyze.scrub_platforms(txt, ["news_rss"]),
                         "La presse le cite comme tendance 2027.")

    def test_plateforme_presente_gardee(self):
        txt = "Vu sur TikTok et Instagram."
        self.assertEqual(analyze.scrub_platforms(txt, ["instagram", "tiktok"]), txt)

    def test_texte_vide_remplace_par_texte_factuel(self):
        t = {"name": "Smugar", "description": "Viral sur TikTok.", "reason": "Très vu sur YouTube.",
             "sources": ["news_rss"], "mention_count": 3, "evidence_ids": []}
        analyze.ground_texts([t], [], use_llm=False)
        self.assertEqual(t["description"], "Smugar : sujet cité dans 3 publications récente(s).")
        self.assertEqual(t["reason"], "Cité dans 3 publications (news_rss).")


# ── 4. Enrichissement en panne ────────────────────────────
class TestEnrichPanne(TempProject):
    def test_panne_restaure_sans_champs_optionnels(self):
        self.write("data/processed/normalized_data.json", RECORDS)
        t = {"name": "Smugar", "category": "food", "description": "d", "google_trends_keywords": ["smugar"],
             "youtube_keywords": ["smugar"], "sources": ["news_rss"], "source_count": 1,
             "mention_count": 2, "evidence_ids": [3, 4], "evidence_urls": [], "reason": "r",
             "status": "watch_single_source", "detected_at": "x"}
        self.write("data/output/trends.json", [])
        self.write("data/output/watchlist.json", [t])
        with mock.patch.object(enrich, "RETRY_SECONDS", 0):
            code = enrich.main([], client=FakeGroq(fail={"all"}))
        self.assertEqual(code, 3)
        w = self.read("data/output/watchlist.json")
        self.assertEqual(w, [t])                                   # sujet intact, sans champs optionnels
        self.assertEqual(self.read("data/output/cycle_lundi.json"), {"mots": ["smugar"]})


# ── 10. lundi.py ──────────────────────────────────────────
class TestLundi(TempProject):
    def test_simulation_sans_reseau_ni_sous_programme(self):
        self.write("data/output/cycle_lundi.json", {"mots": ["cloud cake", "smugar"]})
        with mock.patch("subprocess.run", side_effect=AssertionError("sous-programme interdit")), \
             mock.patch("collect.apify_get", side_effect=AssertionError("Apify interdit")):
            self.assertEqual(lundi.main([]), 0)

    def http(self, post_status, statuts=("en_cours", "termine")):
        h = mock.Mock()
        h.post.return_value = mock.Mock(status_code=post_status, text="", json=lambda: {"id": "abc"})
        h.get.side_effect = [mock.Mock(status_code=200, text="",
                                       json=(lambda s=s: {"statut": s, "etape": "1/2",
                                                          "resultat": {"nouveaux": []}}))
                             for s in statuts]
        return h

    def run_ok(self, mots):
        def runner(cmd):
            self.write("data/output/cycle_lundi.json", {"mots": mots})
            return 0
        return runner

    def test_analyse_en_echec_rien_envoye(self):
        h = self.http(202)
        self.assertEqual(lundi.reel(http=h, runner=lambda cmd: 2), 2)
        h.post.assert_not_called()

    def test_liste_vide_rien_envoye(self):
        h = self.http(202)
        self.assertEqual(lundi.reel(http=h, runner=self.run_ok([])), 0)
        h.post.assert_not_called()

    def test_409_affiche_sans_insister(self):
        h = self.http(409)
        self.assertEqual(lundi.reel(http=h, runner=self.run_ok(["smugar"])), 4)
        self.assertEqual(h.post.call_count, 1)
        h.get.assert_not_called()

    def test_202_puis_suivi_jusqu_a_termine(self):
        h = self.http(202)
        self.assertEqual(lundi.reel(http=h, runner=self.run_ok(["smugar"])), 0)
        url, kwargs = h.post.call_args[0][0], h.post.call_args[1]
        self.assertTrue(url.endswith("/cycle/lundi"))
        self.assertEqual(kwargs["json"], {"mots": ["smugar"]})
        self.assertEqual(h.get.call_count, 2)
        self.assertTrue(h.get.call_args[0][0].endswith("/forecast/abc"))

    def test_erreur_forecastro(self):
        h = self.http(202, statuts=("erreur",))
        self.assertEqual(lundi.reel(http=h, runner=self.run_ok(["smugar"])), 6)


if __name__ == "__main__":
    unittest.main()
