"""
main.py — Lance tout le pipeline dans l'ordre.

Usage :
    python main.py               # collecte (si pas déjà faite) + nettoyage + analyse
    python main.py --no-collect  # seulement nettoyage + analyse (gratuit côté Apify)
"""
import sys

import analyze
import collect
import preprocess

if __name__ == "__main__":
    if "--no-collect" not in sys.argv:
        print("═══ 1/3 Collecte ═══")
        collect.main([])          # les sources déjà collectées sont sautées
    print("\n═══ 2/3 Nettoyage ═══")
    preprocess.main()
    print("\n═══ 3/3 Analyse LLM + vérification ═══")
    analyze.main()
