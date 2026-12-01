"""
collect.py — Étape 1 : collecter les données (UNE SEULE FOIS par source).

Usage :
    python collect.py                       # toutes les sources
    python collect.py food_trend_radar      # une seule source (conseillé pour tester)
    python collect.py tiktok --force        # relancer une source déjà collectée (payant !)
    python collect.py news_rss reddit       # sources gratuites

Sécurité budget :
  - si data/raw/<source>_raw.json existe déjà, la source est SAUTÉE (sauf --force) ;
  - chaque Actor a un plafond (config.MAX_CHARGE_PER_ACTOR_USD ou "max_charge_usd") ;
  - AVANT chaque lancement, on lit sur Apify ce qui a déjà été dépensé : le plafond de
    la source est réduit pour ne jamais dépasser config.TOTAL_BUDGET_USD au total.
"""
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone

from apify_client import ApifyClient
from dotenv import load_dotenv

import config
import free_sources

FREE_COLLECTORS = {
    "news_rss": free_sources.collect_news_rss,
    "reddit": free_sources.collect_reddit,
}
ALL_SOURCES = list(config.ACTORS) + list(FREE_COLLECTORS)


# ── Accès direct à l'API Apify (coûts réels) ──────────────
def apify_get(token: str, path: str) -> dict:
    req = urllib.request.Request(f"https://api.apify.com/v2{path}",
                                 headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)["data"]


def total_spent_usd(token: str) -> float:
    """Somme du coût réel de TOUTES les exécutions du compte (source de vérité : Apify)."""
    total, offset = 0.0, 0
    while True:
        page = apify_get(token, f"/actor-runs?limit=1000&offset={offset}")
        items = page.get("items", [])
        for run in items:
            cost = run.get("usageTotalUsd")
            if cost is None:  # pas toujours présent dans la liste → détail du run
                cost = apify_get(token, f"/actor-runs/{run['id']}").get("usageTotalUsd")
            total += cost or 0
        if len(items) < 1000:
            return total
        offset += 1000


def final_run_cost(token: str, run_id: str) -> float | None:
    """Coût FINAL d'un run (la facturation peut arriver quelques secondes après la fin)."""
    cost = None
    for _ in range(4):
        time.sleep(5)
        cost = apify_get(token, f"/actor-runs/{run_id}").get("usageTotalUsd")
    return cost


def save_cost(source: str, info: dict) -> None:
    costs = {}
    if config.COSTS_FILE.exists():
        costs = json.loads(config.COSTS_FILE.read_text(encoding="utf-8"))
    costs[source] = info
    config.COSTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    config.COSTS_FILE.write_text(json.dumps(costs, ensure_ascii=False, indent=2), encoding="utf-8")


# ── Préparation des paramètres ────────────────────────────
def build_input(source: str) -> dict:
    """Prépare les paramètres envoyés à l'Actor."""
    cfg = config.ACTORS[source]
    run_input = json.loads(json.dumps(cfg["input"]))  # copie

    # Twitter : on ajoute "since:AAAA-MM-JJ" à chaque recherche (fenêtre de collecte)
    if cfg.get("add_since_filter"):
        since = (datetime.now(timezone.utc)
                 - timedelta(days=config.COLLECTION_WINDOW_DAYS)).strftime("%Y-%m-%d")
        run_input["searchTerms"] = [f"{t} since:{since}" for t in run_input["searchTerms"]]
    return run_input


# ── Collecte d'une source Apify ───────────────────────────
def collect_actor(client: ApifyClient, token: str, source: str) -> None:
    out_file = config.RAW_DIR / f"{source}_raw.json"
    cfg = config.ACTORS[source]

    # plafond propre à la source s'il existe, sinon le plafond général…
    max_charge = cfg.get("max_charge_usd", config.MAX_CHARGE_PER_ACTOR_USD)
    # …réduit si le budget total du projet ne le permet pas
    spent = total_spent_usd(token)
    remaining = round(config.TOTAL_BUDGET_USD - spent, 4)
    if remaining < max_charge:
        print(f"[!] {source} : budget restant {remaining:.3f} $ < plafond {max_charge} $ "
              f"(déjà dépensé {spent:.3f} $ / {config.TOTAL_BUDGET_USD} $). Source SAUTÉE.")
        return

    print(f"[→] {source} : lancement de {cfg['actor_id']} (plafond {max_charge} $, "
          f"déjà dépensé {spent:.3f} $ / {config.TOTAL_BUDGET_USD} $)…")
    run = client.actor(cfg["actor_id"]).call(
        run_input=build_input(source),
        max_total_charge_usd=max_charge,
    )
    if run is None:
        print(f"[!] {source} : l'Actor n'a rien renvoyé.")
        return

    # selon la version d'apify-client, "run" est un dict ou un objet
    get = (lambda k, a: run.get(k)) if isinstance(run, dict) else (lambda k, a: getattr(run, a, None))
    dataset_id = get("defaultDatasetId", "default_dataset_id")
    run_id = get("id", "id")
    items = list(client.dataset(dataset_id).iterate_items())

    config.RAW_DIR.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")

    cost = final_run_cost(token, run_id)
    save_cost(source, {"cost_usd": cost, "items": len(items), "run_id": run_id,
                       "date": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    cost_txt = f", coût réel {cost:.3f} $" if isinstance(cost, (int, float)) else ""
    print(f"[✓] {source} : {len(items)} résultats → {out_file}{cost_txt}")


# ── Collecte d'une source gratuite ────────────────────────
def collect_free(source: str) -> None:
    out_file = config.RAW_DIR / f"{source}_raw.json"
    print(f"[→] {source} : collecte gratuite…")
    items = FREE_COLLECTORS[source]()
    config.RAW_DIR.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    save_cost(source, {"cost_usd": 0.0, "items": len(items),
                       "date": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    print(f"[✓] {source} : {len(items)} résultats → {out_file} (gratuit)")


def main(args: list[str]) -> None:
    load_dotenv()
    force = "--force" in args
    wanted = [a for a in args if not a.startswith("--")] or ALL_SOURCES

    unknown = [s for s in wanted if s not in ALL_SOURCES]
    if unknown:
        sys.exit(f"[!] Source(s) inconnue(s) : {unknown}. Choix : {ALL_SOURCES}")

    token = os.environ.get("APIFY_TOKEN")
    if not token and any(s in config.ACTORS for s in wanted):
        sys.exit("[!] APIFY_TOKEN manquant dans le fichier .env")
    client = ApifyClient(token) if token else None

    for source in wanted:
        out_file = config.RAW_DIR / f"{source}_raw.json"
        if out_file.exists() and not force:
            print(f"[=] {source} : déjà collecté ({out_file}), on saute. (--force pour relancer)")
            continue
        try:  # une source qui plante ne bloque pas les autres
            if source in FREE_COLLECTORS:
                collect_free(source)
            else:
                collect_actor(client, token, source)
        except Exception as e:
            print(f"[!] {source} : erreur → {e}")


if __name__ == "__main__":
    main(sys.argv[1:])
