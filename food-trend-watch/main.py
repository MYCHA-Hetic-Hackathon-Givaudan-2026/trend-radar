"""
main.py — Lance tout le pipeline dans l'ordre.

Usage :
    python main.py               # collecte (sources déjà collectées sautées) + nettoyage + analyse + enrichissement
    python main.py --weekly      # LUNDI : archive data/raw/*_raw.json puis recollecte tout, puis la suite
    python main.py --no-collect  # seulement nettoyage + analyse + enrichissement (gratuit côté Apify)

Code de sortie :
    0 = sujets à jour (même si l'enrichissement a échoué : les sujets restent valides,
        sans les champs optionnels ce_qui_se_dit / origine)
    2 = PANNE de l'analyse (LLM ou aucune publication) : data/output/ n'a PAS été modifié
"""
import os
import sys
from pathlib import Path

import analyze
import collect
import enrich
import preprocess


def run(argv: list[str]) -> int:
    if "--no-collect" not in argv:
        print("═══ 1/4 Collecte ═══")
        if "--weekly" in argv:
            collect.main(["--weekly"])   # archive puis recollecte TOUTES les sources
        else:
            collect.main([])             # les sources déjà collectées sont sautées
    print("\n═══ 2/4 Nettoyage ═══")
    preprocess.main()
    print("\n═══ 3/4 Analyse LLM + vérification ═══")
    code = analyze.main([])
    if code != 0:
        print("\n[!] Analyse en panne : enrichissement non lancé, anciens fichiers gardés.")
        return code
    print("\n═══ 4/4 Enrichissement (champs optionnels) ═══")
    try:
        e = enrich.main([])
    except Exception as ex:   # ne doit jamais invalider les sujets déjà écrits
        e = 1
        print(f"[!] enrich.py : {type(ex).__name__} : {ex}")
    if e != 0:
        print("[i] Enrichissement non fait : les sujets restent valides, sans ce_qui_se_dit / origine.")
    return 0


if __name__ == "__main__":
    os.chdir(Path(__file__).resolve().parent)   # chemins de config.py relatifs à ce dossier
    sys.exit(run(sys.argv[1:]))
