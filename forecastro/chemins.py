"""Emplacements des fichiers du projet."""
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
ENTRAINEMENT = RACINE / "data" / "entrainement"
MODELES = RACINE / "models"
# Résultats, caches et données brutes : propres à chaque machine, hors git.
DOSSIER = RACINE / "donnees_locales"
