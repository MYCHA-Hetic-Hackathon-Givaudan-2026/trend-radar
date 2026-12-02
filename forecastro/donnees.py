"""Lecture de la base PostgreSQL, commune à ASTRA et aux briefs. LECTURE SEULE.

Deux adresses (.env) :
- DATABASE_URL        : accès complet (API, chargement, briefs) ;
- ASTRA_DATABASE_URL  : rôle astra_lecture, qui ne voit que les vues v_… et indicateurs.
Les fonctions renvoient des dictionnaires Python. Description des vues : docs/BASE_DE_DONNEES.md.
"""
import os
from contextlib import contextmanager

from dotenv import load_dotenv

from forecastro.chemins import RACINE

load_dotenv(RACINE / ".env")
DELAI_MS = 5000
LIGNES_MAX = 200


class BaseIndisponible(RuntimeError):
    pass


@contextmanager
def connexion(astra=False):
    """Connexion en lecture seule, requêtes coupées après 5 s."""
    import psycopg
    from psycopg.rows import dict_row
    url = os.environ.get("ASTRA_DATABASE_URL" if astra else "DATABASE_URL")
    if not url:
        raise BaseIndisponible(("ASTRA_DATABASE_URL" if astra else "DATABASE_URL") + " absente du .env")
    try:
        c = psycopg.connect(url, row_factory=dict_row, connect_timeout=10)
    except psycopg.OperationalError as e:
        raise BaseIndisponible(f"base injoignable ({str(e).splitlines()[0][:120]})")
    try:
        c.read_only = True
        c.execute(f"SET statement_timeout = {DELAI_MS}")
        yield c
    finally:
        c.close()


def requete(sql, params=None, astra=True, lignes_max=LIGNES_MAX):
    """Exécute UN SELECT et renvoie au plus `lignes_max` lignes. Pour ASTRA : astra=True."""
    import psycopg
    s = sql.strip().rstrip(";").strip()
    if not s.lower().startswith(("select", "with")) or ";" in s:
        raise ValueError("une seule requête SELECT est permise")
    with connexion(astra) as c:
        try:
            cur = c.execute(s, params)
            return [dict(r) for r in cur.fetchmany(lignes_max)]
        except psycopg.Error as e:
            raise ValueError(f"requête refusée : {str(e).splitlines()[0][:200]}")


def lister_sujets():
    """Une ligne par sujet : mot, catégorie, suivi, verdict, score, t0, dernière veille."""
    return requete("SELECT * FROM v_sujets ORDER BY mot")


def lire_sujet(mot):
    """Le JSON complet de la dernière veille du sujet (même format que GET /resultat), ou None.
    Accès complet requis (DATABASE_URL)."""
    from forecastro.sources.apify import slug
    lignes = requete("SELECT v.resultat FROM veilles v JOIN sujets s ON s.id = v.sujet_id "
                     "WHERE s.cle = %s ORDER BY v.releve_le DESC, v.cree_le DESC LIMIT 1",
                     (slug(mot),), astra=False)
    return lignes[0]["resultat"] if lignes else None


def kpis(mot):
    return requete("SELECT * FROM v_kpis WHERE mot = %s ORDER BY source, indicateur", (mot,))


def regions(mot, n=10):
    return requete("SELECT pays, iso, interet, rang, periode FROM v_regions WHERE mot = %s "
                   "ORDER BY rang LIMIT %s", (mot, n))


def contenus(mot, n=10):
    """Vidéos, Reels et tweets les plus vus du sujet."""
    return requete("SELECT plateforme, type, titre, texte, url, publie_le, vues, likes "
                   "FROM v_contenus WHERE mot = %s ORDER BY vues DESC NULLS LAST LIMIT %s", (mot, n))


def commentaires(mot, sentiment=None, recherche=None, n=15):
    """Commentaires YouTube anonymisés, du plus récent au plus ancien.
    sentiment : 'positif', 'negatif', 'neutre' ; recherche : mot à trouver dans le texte."""
    sql = "SELECT texte, publie_le, sentiment, intention, video_titre FROM v_commentaires WHERE mot = %s"
    p = [mot]
    if sentiment:
        sql += " AND sentiment = %s"
        p.append(sentiment)
    if recherche:
        sql += " AND texte ILIKE %s"
        p.append("%" + recherche + "%")
    return requete(sql + " AND texte IS NOT NULL ORDER BY publie_le DESC LIMIT %s", p + [n])
