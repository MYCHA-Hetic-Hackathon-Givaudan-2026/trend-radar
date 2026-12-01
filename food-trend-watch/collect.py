"""
collect.py — Étape 1 : collecter les données.

Usage :
    python collect.py                       # toutes les sources (celles déjà collectées sont sautées)
    python collect.py food_trend_radar      # une seule source (conseillé pour tester)
    python collect.py tiktok --force        # relancer une source déjà collectée (payant !)
    python collect.py news_rss reddit       # sources gratuites
    python collect.py --weekly              # LUNDI : archive les données de la semaine passée,
                                            #         puis recollecte TOUTES les sources

Mode hebdomadaire (--weekly) : data/raw/*_raw.json est déplacé dans data/raw/archive/AAAA-MM-JJ/
AVANT de collecter. Une source qui échoue n'a donc plus de fichier brut : son ancienne
collecte n'est jamais reprise comme si elle était nouvelle.

Sécurité budget :
  - chaque Actor a un plafond par exécution (config.MAX_CHARGE_PER_ACTOR_USD ou "max_charge_usd") ;
  - plafond MENSUEL (config.MONTHLY_BUDGET_USD) calculé sur les seules exécutions de CE projet,
    notées dans le journal data/raw/apify_runs.jsonl (date, run_id, coût), même échouées ;
  - avant chaque lancement : si (dépensé ce mois + plafond de la source) dépasse le budget
    mensuel, la source est SAUTÉE.
"""
import json
import os
import shutil
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone

import config
import free_sources

FREE_COLLECTORS = {
    "news_rss": free_sources.collect_news_rss,
    "reddit": free_sources.collect_reddit,
}
ALL_SOURCES = list(config.ACTORS) + list(FREE_COLLECTORS)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


# ── Accès direct à l'API Apify (coûts réels, gratuit) ─────
def apify_get(token: str, path: str) -> dict:
    req = urllib.request.Request(f"https://api.apify.com/v2{path}",
                                 headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)["data"]


def final_run_cost(token: str, run_id: str, get=apify_get) -> float | None:
    """Coût FINAL d'un run (la facturation peut arriver quelques secondes après la fin)."""
    cost = None
    for _ in range(4):
        time.sleep(5)
        try:
            cost = get(token, f"/actor-runs/{run_id}").get("usageTotalUsd")
        except Exception:
            pass
    return cost


# ── Journal des exécutions et budget mensuel ──────────────
def journal_append(entry: dict) -> None:
    """Ajoute UNE ligne JSON au journal (jamais réécrit : on ne perd aucune exécution)."""
    config.RUNS_JOURNAL_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(config.RUNS_JOURNAL_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def read_journal() -> list[dict]:
    if not config.RUNS_JOURNAL_FILE.exists():
        return []
    out = []
    for line in config.RUNS_JOURNAL_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                print(f"[!] ligne illisible ignorée dans {config.RUNS_JOURNAL_FILE}")
    return out


def spent_this_month(token: str | None, now: datetime | None = None, get=apify_get) -> float:
    """Coût des exécutions de CE projet pendant le mois civil (UTC) en cours.
    Chaque run_id n'est compté qu'une fois ; son coût est relu sur Apify quand c'est possible
    (il peut augmenter après la fin du run), sinon on garde celui du journal."""
    month = (now or now_utc()).strftime("%Y-%m")
    latest = {}
    for i, e in enumerate(read_journal()):
        if str(e.get("date", ""))[:7] == month:
            latest[e.get("run_id") or f"sans-id-{i}"] = e   # dernière ligne d'un run_id = la plus à jour
    total = 0.0
    for run_id, e in latest.items():
        cost = e.get("cost_usd")
        if token and e.get("run_id"):
            try:
                fresh = get(token, f"/actor-runs/{run_id}").get("usageTotalUsd")
                cost = fresh if fresh is not None else cost
            except Exception:
                pass
        if cost is None:   # coût inconnu (panne réseau) : on compte le plafond, par prudence
            cost = e.get("max_charge_usd") or 0.0
        total += cost
    return total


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
        since = (now_utc() - timedelta(days=config.COLLECTION_WINDOW_DAYS)).strftime("%Y-%m-%d")
        run_input["searchTerms"] = [f"{t} since:{since}" for t in run_input["searchTerms"]]
    return run_input


def _runs_started_after(token: str, actor_id: str, start: datetime, get=apify_get) -> list[dict]:
    """Runs de cet Actor lancés depuis `start` (pour journaliser un run dont l'appel a planté)."""
    try:
        items = get(token, f"/acts/{actor_id.replace('/', '~')}/runs?desc=1&limit=5").get("items", [])
    except Exception:
        return []
    return [r for r in items if str(r.get("startedAt", "")) >= start.strftime("%Y-%m-%dT%H:%M:%S")]


# ── Collecte d'une source Apify ───────────────────────────
def collect_actor(client, token: str, source: str, get=apify_get) -> None:
    out_file = config.RAW_DIR / f"{source}_raw.json"
    cfg = config.ACTORS[source]
    max_charge = cfg.get("max_charge_usd", config.MAX_CHARGE_PER_ACTOR_USD)

    spent = spent_this_month(token, get=get)
    if spent + max_charge > config.MONTHLY_BUDGET_USD:
        print(f"[!] {source} : déjà {spent:.3f} $ ce mois-ci + plafond {max_charge} $ > budget mensuel "
              f"{config.MONTHLY_BUDGET_USD} $. Source SAUTÉE.")
        return

    print(f"[→] {source} : lancement de {cfg['actor_id']} (plafond {max_charge} $, "
          f"déjà {spent:.3f} $ / {config.MONTHLY_BUDGET_USD} $ ce mois-ci)…")
    start = now_utc() - timedelta(seconds=5)
    base = {"source": source, "actor_id": cfg["actor_id"], "max_charge_usd": max_charge}
    try:
        run = client.actor(cfg["actor_id"]).call(
            run_input=build_input(source),
            max_total_charge_usd=max_charge,
        )
    except Exception as e:
        # l'appel a planté : on note quand même les runs éventuellement lancés (ils peuvent coûter)
        runs = _runs_started_after(token, cfg["actor_id"], start, get)
        for r in runs:
            journal_append({**base, "date": now_utc().isoformat(timespec="seconds"),
                            "run_id": r.get("id"), "status": r.get("status") or "INCONNU",
                            "cost_usd": r.get("usageTotalUsd"), "items": None,
                            "error": f"{type(e).__name__} : {e}"[:300]})
        if not runs:
            journal_append({**base, "date": now_utc().isoformat(timespec="seconds"),
                            "run_id": None, "status": "APPEL_ECHOUE", "cost_usd": None,
                            "items": None, "error": f"{type(e).__name__} : {e}"[:300]})
        raise
    if run is None:
        journal_append({**base, "date": now_utc().isoformat(timespec="seconds"), "run_id": None,
                        "status": "AUCUN_RUN", "cost_usd": 0.0, "items": 0})
        print(f"[!] {source} : l'Actor n'a rien renvoyé.")
        return

    # selon la version d'apify-client, "run" est un dict ou un objet
    get_field = (lambda k, a: run.get(k)) if isinstance(run, dict) else (lambda k, a: getattr(run, a, None))
    dataset_id = get_field("defaultDatasetId", "default_dataset_id")
    run_id = get_field("id", "id")
    status = str(get_field("status", "status") or "INCONNU")
    status = status.split(".")[-1].upper()   # enum éventuel « ActorJobStatus.SUCCEEDED »

    items = []
    try:
        items = list(client.dataset(dataset_id).iterate_items()) if dataset_id else []
    finally:
        cost = final_run_cost(token, run_id, get) if run_id else None
        journal_append({**base, "date": now_utc().isoformat(timespec="seconds"), "run_id": run_id,
                        "status": status, "cost_usd": cost, "items": len(items)})
    save_cost(source, {"cost_usd": cost, "items": len(items), "run_id": run_id, "status": status,
                       "date": now_utc().isoformat(timespec="seconds")})

    if not items:
        print(f"[!] {source} : run {status}, aucun résultat → pas de fichier brut (coût {cost} $)")
        return
    config.RAW_DIR.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    cost_txt = f", coût réel {cost:.3f} $" if isinstance(cost, (int, float)) else ""
    note = "" if status == "SUCCEEDED" else f" (run {status} : résultats partiels)"
    print(f"[✓] {source} : {len(items)} résultats → {out_file}{cost_txt}{note}")


# ── Collecte d'une source gratuite ────────────────────────
def collect_free(source: str) -> None:
    out_file = config.RAW_DIR / f"{source}_raw.json"
    print(f"[→] {source} : collecte gratuite…")
    items = FREE_COLLECTORS[source]()
    save_cost(source, {"cost_usd": 0.0, "items": len(items),
                       "date": now_utc().isoformat(timespec="seconds")})
    if not items:
        print(f"[!] {source} : aucun résultat → pas de fichier brut")
        return
    config.RAW_DIR.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[✓] {source} : {len(items)} résultats → {out_file} (gratuit)")


# ── Mode hebdomadaire ─────────────────────────────────────
def archive_raw(today: str | None = None) -> list:
    """Déplace data/raw/*_raw.json dans data/raw/archive/AAAA-MM-JJ/ (suffixe -2, -3… si le
    dossier du jour existe déjà). Renvoie la liste des fichiers archivés."""
    files = sorted(config.RAW_DIR.glob("*_raw.json"))
    if not files:
        return []
    day = today or now_utc().strftime("%Y-%m-%d")
    target, n = config.ARCHIVE_DIR / day, 2
    while target.exists():
        target, n = config.ARCHIVE_DIR / f"{day}-{n}", n + 1
    target.mkdir(parents=True)
    moved = []
    for f in files:
        shutil.move(str(f), str(target / f.name))
        moved.append(target / f.name)
    print(f"[i] {len(moved)} fichier(s) brut(s) de la semaine passée archivé(s) → {target}")
    return moved


def weekly(today: str | None = None, collect=None) -> None:
    """Lundi : archiver les données brutes, puis tout recollecter."""
    archive_raw(today)
    (collect or main)([])


def main(args: list[str]) -> None:
    config.load_env()
    if "--weekly" in args:
        weekly(collect=main)
        return
    force = "--force" in args
    wanted = [a for a in args if not a.startswith("--")] or ALL_SOURCES

    unknown = [s for s in wanted if s not in ALL_SOURCES]
    if unknown:
        sys.exit(f"[!] Source(s) inconnue(s) : {unknown}. Choix : {ALL_SOURCES}")

    token = os.environ.get("APIFY_TOKEN")
    if not token and any(s in config.ACTORS for s in wanted):
        sys.exit("[!] APIFY_TOKEN manquant (fichier .env ou FTW_ENV_FILE)")
    client = None
    if token:
        from apify_client import ApifyClient
        client = ApifyClient(token)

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
