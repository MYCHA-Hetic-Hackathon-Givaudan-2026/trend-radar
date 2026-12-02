"""Vérifie que chaque nombre d'un texte écrit par le LLM vient des données lues.

Un pourcentage doit venir d'une part ou d'une variation, des points d'un champ en points :
« 92 % » n'est pas justifié par « 92 vidéos ». Limite : on ne vérifie pas que le nombre est
attribué au bon KPI, ni les affirmations sans nombre.

Usage : faux = non_justifies(texte, [donnees_lues, question]) ; si faux, refaire ou refuser.
"""
import re

ESP = r"[   ]"
NOMBRE = re.compile(rf"(?<![\w.,])(\d{{1,3}}(?:{ESP}\d{{3}})+|\d+)(?:[.,](\d+))?"
                    rf"(?:{ESP}*(milliards?|millions?|M\b|k\b))?(?:{ESP}*(%|pour ?cent|points?\b|pts?\b))?",
                    re.IGNORECASE)
ECHELLE = {"k": 1e3, "m": 1e6, "million": 1e6, "millions": 1e6, "milliard": 1e9, "milliards": 1e9}
PART = re.compile(r"^(part_|taux_|variation(?!_pts)|valeur_avant)")


def _valeurs(x, cle=""):
    """(nature, nombre) : 'pct' pour une part ou une variation, 'pts' pour des points, sinon 'nb'."""
    if isinstance(x, bool) or x is None:
        return
    if isinstance(x, (int, float)):
        v = abs(float(x))
        yield "nb", v
        if "_pts" in cle:
            yield "pts", v
        elif (PART.match(cle) or cle == "valeur") and v <= 1:
            yield "pct", v * 100
        elif PART.match(cle) and not cle.startswith("valeur_avant"):
            yield "pct", v * 100
    elif isinstance(x, str):
        for m in NOMBRE.finditer(x):
            v = float(re.sub(r"\D", "", m[1]) + "." + (m[2] or "0"))
            yield "nb", v
            if m[4]:
                s = m[4].lower()
                yield ("pts" if s.startswith(("po", "pt")) and not s.startswith("pour") else "pct"), v
        for n in re.findall(r"\d+", x):  # dates et codes : 2026-05
            yield "nb", float(n)
    elif isinstance(x, dict):
        for k, v in x.items():
            yield from _valeurs(v, str(k))
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from _valeurs(v, cle)


def non_justifies(texte, sources):
    """Nombres du texte qui ne sont l'arrondi d'aucune valeur lue de même nature."""
    permis = {"nb": set(), "pct": set(), "pts": set()}
    for nature, v in _valeurs(sources):
        permis[nature].add(v)
    faux = []
    for m in NOMBRE.finditer(texte):
        entier, deci, unite, suffixe = m.groups()
        val, nd = float(re.sub(r"\D", "", entier) + "." + (deci or "0")), len(deci or "")
        suffixe = (suffixe or "").lower()
        nature = "pct" if suffixe == "%" or suffixe.startswith("pour") else "pts" if suffixe else "nb"
        ech = ECHELLE.get((unite or "").lower(), 1)
        if not any(abs(round(v / ech, nd) - val) < 10 ** -(nd + 3) for v in permis[nature]):
            faux.append(m.group(0).strip())
    return faux
