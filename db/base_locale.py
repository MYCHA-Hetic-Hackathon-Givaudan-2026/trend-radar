"""Crée une base PostgreSQL LOCALE de développement, identique à celle de production :
schéma, rôle astra_lecture, puis nos données (sans aucun appel payant).

Prérequis : un PostgreSQL qui tourne sur la machine (ex. `brew install postgresql@16`,
puis `brew services start postgresql@16`).

    python db/base_locale.py --admin postgresql://localhost/postgres --dossier data/forecastro

Attention : la base `forecastro_local` est supprimée puis recréée. Le script affiche ensuite
les deux lignes à mettre dans .env.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from db.charger import charger  # noqa: E402
from forecastro.chemins import DOSSIER, RACINE  # noqa: E402

NOM = "forecastro_local"
MDP = "astra_local"  # base locale seulement : ne jamais réutiliser ce mot de passe ailleurs
VUES = ("indicateurs, v_sujets, v_dernieres_veilles, v_kpis, v_regions, v_contenus, "
        "v_commentaires, v_manquants, v_historique")


def avec_base(url, nom):
    """Même adresse, autre base : postgresql://u@h:p/postgres -> postgresql://u@h:p/nom"""
    debut, _, fin = url.partition("?")
    return debut.rsplit("/", 1)[0] + "/" + nom + ("?" + fin if fin else "")


def creer(admin, dossier, anciens=()):
    import psycopg
    with psycopg.connect(admin, autocommit=True) as c:
        c.execute(f"DROP DATABASE IF EXISTS {NOM} WITH (FORCE)")
        c.execute(f"CREATE DATABASE {NOM}")
        if not c.execute("SELECT 1 FROM pg_roles WHERE rolname = 'astra_lecture'").fetchone():
            c.execute("CREATE ROLE astra_lecture LOGIN")
        c.execute(f"ALTER ROLE astra_lecture PASSWORD '{MDP}'")
    url = avec_base(admin, NOM)
    with psycopg.connect(url, autocommit=True) as c:
        c.execute((RACINE / "db" / "schema.sql").read_text())
        c.execute(f"GRANT CONNECT ON DATABASE {NOM} TO astra_lecture")
        c.execute("GRANT USAGE ON SCHEMA public TO astra_lecture")
        c.execute(f"GRANT SELECT ON {VUES} TO astra_lecture")
        c.execute("ALTER ROLE astra_lecture SET statement_timeout = '5s'")
        c.execute("ALTER ROLE astra_lecture SET default_transaction_read_only = on")
    bilan = charger(url, dossier, anciens)
    hote = url.split("@", 1)[1] if "@" in url else url.split("//", 1)[1]
    return url, f"postgresql://astra_lecture:{MDP}@{hote}", bilan


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--admin", default="postgresql://localhost/postgres",
                   help="adresse d'un compte qui peut créer une base (défaut : postgresql://localhost/postgres)")
    a.add_argument("--dossier", default=str(DOSSIER), help="dossier de données de l'API")
    a.add_argument("--ancien", action="append", default=[], help="JSON d'une veille passée, à ajouter")
    o = a.parse_args()
    url, url_astra, bilan = creer(o.admin, o.dossier, o.ancien)
    print("Chargé :", ", ".join(f"{t} {n}" for t, n in bilan.items()))
    print("\nÀ mettre dans .env :")
    print(f"DATABASE_URL={url}")
    print(f"ASTRA_DATABASE_URL={url_astra}")


if __name__ == "__main__":
    main()
