# ASTRA et briefs : travailler à deux

| | Data 1 | Data 2 |
|---|---|---|
| Sujet | **ASTRA** : répond aux questions sur les signaux | **Briefs** : Managers, Commerciaux, Équipes créatives |
| Dossier | `forecastro/astra/` | `forecastro/briefs/` |
| Route | `POST /astra` | `POST /brief` |
| Branche | `astra` (partie de `commun`) | `briefs` (partie de `commun`) |
| Tests | `tests/test_astra.py` | `tests/test_briefs.py` |
| Accès base | `ASTRA_DATABASE_URL` : lecture seule, vues `v_…` | `DATABASE_URL` |

Laboratoires et Supply : la route répond déjà « Bientôt disponible : données manquantes ».

## Règles
1. **Chacun ne modifie que son dossier et ses tests.**
2. **Les fichiers communs ne bougent plus** sans prévenir l'autre (pull request relue) :
   `forecastro/donnees.py`, `forecastro/ia/llm.py`, `forecastro/ia/verification.py`, `db/`.
3. **Une clé Groq chacun** (`GROQ_API_KEY`) : le plan gratuit est limité par compte.
4. **Changement de la base = un fichier de migration** (`db/migrations/002_….sql`), jamais à la main.
5. **Format de réponse annoncé au tech** : il est écrit dans `routes.py` de chaque dossier.

## Les fichiers communs

| Fichier | Fonctions |
|---|---|
| `forecastro/donnees.py` | `lister_sujets()`, `lire_sujet(mot)` (JSON complet), `kpis(mot)`, `regions(mot)`, `contenus(mot)`, `commentaires(mot, sentiment, recherche)`, `requete(sql)` (un SELECT, 5 s, 200 lignes) |
| `forecastro/ia/llm.py` | `discuter(messages, outils=None, json_attendu=False)` : appel à Groq, attente courte si saturé, `LLMIndisponible` sinon |
| `forecastro/ia/verification.py` | `non_justifies(texte, sources)` : nombres du texte absents des données |
| `db/charger.py` | Remplit la base avec les données de l'API (relançable sans doublon) |
| `db/base_locale.py` | Crée une base locale complète pour développer |

Les vues et les tables sont décrites dans [BASE_DE_DONNEES.md](BASE_DE_DONNEES.md).

## Installer sa base de test (Mac)

En attendant la base en ligne (Neon), chacun travaille sur une copie locale, identique.

```bash
brew install postgresql@16 && brew services start postgresql@16
python db/base_locale.py --dossier CHEMIN/vers/donnees   # dossier qui contient sorties/, brut/, cache_llm/
```

Le script (re)crée la base `forecastro_local` : schéma, rôle `astra_lecture`, puis nos données,
sans aucun appel externe. Il affiche les deux lignes à copier dans `.env` (`DATABASE_URL`,
`ASTRA_DATABASE_URL`). Ajouter `GROQ_API_KEY=…` (sa propre clé).
Quand la base en ligne existe, il suffit de remplacer ces deux lignes.

Sans données brutes, les 3 exemples suffisent : copier `exemples/*.json` dans
`CHEMIN/sorties/`. Il n'y aura alors ni vidéos ni commentaires en base.

**Mise à jour automatique :** à la fin de chaque cycle du lundi et du jeudi, l'API recopie ses
résultats dans la base (`charger_base` dans `forecastro/cycle.py`) si `DATABASE_URL` existe.
Relancer `python db/charger.py` à la main ne crée pas de doublon.

Tests : `python -m pytest`. Ils ne touchent jamais la base du `.env`. Ceux de la base tournent avec
`TEST_DATABASE_URL` (base vide) et `ASTRA_TEST_DATABASE_URL` (base chargée, rôle `astra_lecture`).
