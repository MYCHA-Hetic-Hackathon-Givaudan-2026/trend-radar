"""
lundi.py — Le cycle du lundi : collecte de la semaine, analyse, puis envoi des mots à Forecastro.

Usage :
    python lundi.py          # SIMULATION (par défaut) : n'exécute RIEN, n'envoie RIEN,
                             # affiche seulement ce qui serait fait
    python lundi.py --reel   # pour de vrai : main.py --weekly (payant : Apify), puis
                             # POST {FORECASTRO_URL}/cycle/lundi et suivi du calcul

Envoi : POST /cycle/lundi {"mots": [...]} (contenu de data/output/cycle_lundi.json).
Forecastro répond 202 + un id ; on suit GET /forecast/{id} jusqu'à "termine" ou "erreur".
409 = un calcul tourne déjà côté Forecastro : on l'affiche et on n'insiste pas.
Rien n'est envoyé si l'analyse a échoué ou si la liste de mots est vide.

FORECASTRO_URL se règle dans .env (défaut : http://127.0.0.1:8001).

Codes de sortie : 0 ok (ou rien à envoyer) · 2 analyse en panne · 4 Forecastro occupé (409)
· 5 envoi refusé · 6 calcul Forecastro en erreur · 7 suivi abandonné (trop long ou réseau)
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import config

HERE = Path(__file__).resolve().parent


def forecastro_url() -> str:
    return (os.environ.get("FORECASTRO_URL") or config.FORECASTRO_URL_DEFAULT).rstrip("/")


def read_mots() -> list[str] | None:
    if not config.CYCLE_LUNDI_FILE.exists():
        return None
    return json.loads(config.CYCLE_LUNDI_FILE.read_text(encoding="utf-8")).get("mots", [])


def simulate() -> int:
    """Affiche le plan. Aucun appel réseau, aucune collecte, aucun sous-programme."""
    import collect   # lecture du journal local seulement (token=None → pas d'appel à Apify)
    spent = collect.spent_this_month(None)
    url = forecastro_url()
    mots = read_mots()
    print("═══ SIMULATION du lundi (rien n'est exécuté ni envoyé) ═══")
    print(f"1. python main.py --weekly")
    print(f"   - archiverait data/raw/*_raw.json dans {config.ARCHIVE_DIR}/AAAA-MM-JJ/")
    print(f"   - recollecterait : {', '.join(collect.ALL_SOURCES)}")
    print(f"   - budget Apify du mois (journal local) : {spent:.3f} $ / {config.MONTHLY_BUDGET_USD} $")
    print(f"   - puis nettoyage, analyse (Groq), enrichissement")
    print(f"2. Si l'analyse réussit et que la liste n'est pas vide :")
    print(f"   POST {url}/cycle/lundi")
    if mots is None:
        print(f"   avec les mots de {config.CYCLE_LUNDI_FILE} (fichier absent pour l'instant)")
    else:
        print(f"   avec {{\"mots\": {json.dumps(mots, ensure_ascii=False)}}}")
        print(f"   (mots de la DERNIÈRE analyse ; le vrai lundi les recalcule après la collecte)")
    print(f"3. Suivi de GET {url}/forecast/{{id}} toutes les {config.LUNDI_POLL_SECONDS} s "
          f"jusqu'à « termine » ou « erreur » (au plus {config.LUNDI_POLL_MAX_HOURS} h)")
    print("\nPour lancer pour de vrai : python lundi.py --reel")
    return 0


def follow(http, url: str, ident: str, sleep=None, clock=None) -> int:
    sleep, clock = sleep or time.sleep, clock or time.time
    deadline = clock() + config.LUNDI_POLL_MAX_HOURS * 3600
    last_step, net_errors = None, 0
    while clock() < deadline:
        try:
            r = http.get(f"{url}/forecast/{ident}", timeout=30)
            net_errors = 0
        except Exception as e:
            net_errors += 1
            print(f"[!] suivi : {type(e).__name__} : {e}")
            if net_errors >= 10:
                print("[!] Forecastro ne répond plus : suivi abandonné (le calcul continue peut-être).")
                return 7
            sleep(config.LUNDI_POLL_SECONDS)
            continue
        if r.status_code != 200:
            print(f"[!] suivi : HTTP {r.status_code} {r.text[:200]}")
            return 7
        t = r.json()
        if t.get("statut") == "termine":
            res = t.get("resultat") or {}
            print("[✓] Forecastro : cycle du lundi terminé")
            for k in ("nouveaux", "actualises", "ecartes", "erreurs"):
                print(f"    {k} : {json.dumps(res.get(k, []), ensure_ascii=False)[:500]}")
            return 0
        if t.get("statut") == "erreur":
            print(f"[!] Forecastro : erreur → {t.get('erreur')}")
            return 6
        if t.get("etape") != last_step:
            last_step = t.get("etape")
            print(f"    … {last_step}")
        sleep(config.LUNDI_POLL_SECONDS)
    print(f"[!] Toujours en cours après {config.LUNDI_POLL_MAX_HOURS} h : suivi abandonné "
          f"(id {ident}, à suivre sur GET /forecast/{ident}).")
    return 7


def reel(http=None, runner=None, sleep=None, clock=None) -> int:
    start = (clock or time.time)()
    print("═══ 1/2 Collecte, analyse, enrichissement (main.py --weekly) ═══")
    rc = (runner or (lambda cmd: subprocess.run(cmd, cwd=HERE).returncode))(
        [sys.executable, "main.py", "--weekly"])
    if rc != 0:
        print(f"[!] main.py a échoué (code {rc}) : RIEN n'est envoyé à Forecastro.")
        return rc
    f = config.CYCLE_LUNDI_FILE
    if not f.exists() or f.stat().st_mtime < start - 1:
        print(f"[!] {f} n'a pas été régénéré par cette analyse : RIEN n'est envoyé.")
        return 2
    mots = read_mots()
    if not mots:
        print("[i] Aucun mot cette semaine : rien à envoyer à Forecastro.")
        return 0

    if http is None:
        import httpx as http
    url = forecastro_url()
    print(f"\n═══ 2/2 Envoi à Forecastro : POST {url}/cycle/lundi ═══")
    print(f"    mots : {mots}")
    try:
        r = http.post(f"{url}/cycle/lundi", json={"mots": mots}, timeout=60)
    except Exception as e:
        print(f"[!] Forecastro injoignable ({type(e).__name__} : {e}) : rien n'a été envoyé.")
        return 5
    if r.status_code == 409:
        print("[!] Forecastro répond 409 : un calcul est déjà en cours. Rien n'est relancé ; "
              "réessayer plus tard avec : python lundi.py --reel (ou envoyer cycle_lundi.json à la main).")
        return 4
    if r.status_code != 202:
        print(f"[!] Envoi refusé : HTTP {r.status_code} {r.text[:300]}")
        return 5
    ident = r.json().get("id")
    print(f"[✓] Accepté (202), id = {ident}. Suivi…")
    return follow(http, url, ident, sleep, clock)


def main(argv: list[str]) -> int:
    config.load_env()
    return reel() if "--reel" in argv else simulate()


if __name__ == "__main__":
    os.chdir(HERE)   # les chemins de config.py sont relatifs à ce dossier
    sys.exit(main(sys.argv[1:]))
