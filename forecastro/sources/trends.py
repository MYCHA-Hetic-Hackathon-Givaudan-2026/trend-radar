"""Accès à Google Trends (monde entier, recherche web) par un vrai navigateur.

Même méthode que pour constituer la base : API interne appelée depuis une page
trends.google.com ouverte. Pauses longues entre requêtes ; un 429 déclenche une
pause de 6 min. Chaque réponse est gardée en cache sur disque.
"""
import hashlib
import json
import re
import time
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote

from forecastro.chemins import DOSSIER

CACHE = DOSSIER / "cache_trends"
PROFIL = DOSSIER / "profil_navigateur"

PAUSE = 18          # secondes entre deux requêtes
PAUSE_BLOCAGE = 360  # secondes après un 429
ESSAIS = 3


class TrendsIndisponible(RuntimeError):
    """Google Trends n'a pas répondu : on s'arrête, on n'invente rien."""


class Trends:
    """À utiliser dans un `with` : ouvre le navigateur au premier besoin réseau."""

    def __init__(self, visible=True):
        self.visible = visible
        self._pw = self._ctx = self._page = None
        self._dernier = 0.0

    def __enter__(self):
        return self

    def __exit__(self, *_):
        if self._ctx:
            self._ctx.close()
        if self._pw:
            self._pw.stop()

    # ---------- réseau ----------
    def _ouvrir(self):
        if self._page:
            return
        from playwright.sync_api import sync_playwright
        PROFIL.mkdir(parents=True, exist_ok=True)
        self._pw = sync_playwright().start()
        self._ctx = self._pw.chromium.launch_persistent_context(
            str(PROFIL), channel="chrome", headless=not self.visible, locale="en-US")
        self._page = self._ctx.new_page()
        self._page.goto("https://trends.google.com/trends/", wait_until="domcontentloaded",
                        timeout=60000)
        self._dernier = time.time()

    def _get(self, chemin):
        self._ouvrir()
        for essai in range(ESSAIS):
            attente = PAUSE - (time.time() - self._dernier)
            if attente > 0:
                time.sleep(attente)
            statut, texte = self._page.evaluate(
                "async u => { const r = await fetch(u, {credentials: 'include'});"
                " return [r.status, await r.text()]; }", chemin)
            self._dernier = time.time()
            if statut == 200:
                return json.loads(re.sub(r"^\)\]\}',?\s*", "", texte))
            print(f"[trends] HTTP {statut} (essai {essai + 1}/{ESSAIS})", flush=True)
            if essai < ESSAIS - 1:
                time.sleep(PAUSE_BLOCAGE if statut == 429 else PAUSE)
        raise TrendsIndisponible(f"Google Trends : HTTP {statut} après {ESSAIS} essais")

    def _widget(self, mot, periode, nom):
        """nom : 'TIMESERIES' ou 'GEO_MAP'. Renvoie la réponse brute (avec cache)."""
        jour = datetime.now(timezone.utc).date().isoformat()
        # Le cache dépend du jour : une courbe ouverte (fin = aujourd'hui) change.
        cle = hashlib.sha1(f"{mot}|{periode}|{nom}|{jour}".encode()).hexdigest()[:16]
        f = CACHE / f"{cle}.json"
        if f.exists():
            return json.loads(f.read_text())["reponse"]
        w = self._explore(mot, periode).get(nom)
        if not w:
            raise TrendsIndisponible(f"pas de widget {nom} pour « {mot} » ({periode})")
        point = {"TIMESERIES": "multiline", "GEO_MAP": "comparedgeo"}[nom]
        req = quote(json.dumps(w["request"], separators=(",", ":")))
        rep = self._get(f"/trends/api/widgetdata/{point}?hl=en-US&tz=0&req={req}"
                        f"&token={quote(w['token'])}")
        CACHE.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"mot": mot, "periode": periode, "widget": nom,
                                 "releve": jour, "requete": w["request"], "reponse": rep}))
        return rep

    def _explore(self, mot, periode):
        req = {"comparisonItem": [{"keyword": mot, "geo": "", "time": periode}],
               "category": 0, "property": ""}
        d = self._get("/trends/api/explore?hl=en-US&tz=0&req="
                      + quote(json.dumps(req, separators=(",", ":"))))
        return {w["id"]: w for w in d["widgets"]}

    # ---------- courbes ----------
    def courbe(self, mot, periode):
        """Liste de points {date, v, partiel}. « <1 » vaut 0 (Google envoie déjà 0)."""
        pts = self._widget(mot, periode, "TIMESERIES")["default"]["timelineData"]
        return [{"date": datetime.fromtimestamp(int(p["time"]), timezone.utc).date().isoformat(),
                 "v": float(p["value"][0]), "partiel": bool(p.get("isPartial"))} for p in pts]

    def mensuelle(self, mot, fin=None):
        """Courbe mensuelle depuis 2004, mois complets seulement."""
        fin = fin or datetime.now(timezone.utc).date()
        pts = self.courbe(mot, f"2004-01-01 {fin.isoformat()}")
        mois_fin = fin.isoformat()[:7]
        complet = (fin + timedelta(days=1)).month != fin.month
        return [(p["date"][:7], p["v"]) for p in pts
                if not p["partiel"] and (p["date"][:7] < mois_fin or complet)]

    def hebdo(self, mot, fin: date):
        """Courbe hebdo sur les 3 ans qui finissent à `fin`, téléchargée telle quelle."""
        debut = fin.replace(year=fin.year - 3) if (fin.month, fin.day) != (2, 29) \
            else date(fin.year - 3, 2, 28)
        pts = self.courbe(mot, f"{debut.isoformat()} {fin.isoformat()}")
        ecarts = {(date.fromisoformat(b["date"]) - date.fromisoformat(a["date"])).days
                  for a, b in zip(pts, pts[1:])}
        if ecarts != {7}:
            raise TrendsIndisponible(f"courbe non hebdomadaire (écarts {sorted(ecarts)} jours)")
        return pts

    def journaliere(self, mot):
        """Derniers 3 mois, un point par jour."""
        return self.courbe(mot, "today 3-m")

    def regions(self, mot, periode):
        """Intérêt par pays : nom et code ISO tels que fournis par Google."""
        lignes = self._widget(mot, periode, "GEO_MAP")["default"]["geoMapData"]
        out = [{"region": l["geoName"], "iso": l["geoCode"], "interet": int(l["value"][0])}
               for l in lignes if l["hasData"][0] and l["value"][0] > 0]
        return sorted(out, key=lambda r: -r["interet"])
