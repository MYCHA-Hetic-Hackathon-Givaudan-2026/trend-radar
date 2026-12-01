"""T0 (décollage) et filtres sur la courbe mensuelle Google Trends.

Convention validée le 30/11/2026 : T0 = 1er des 3 mois consécutifs au-dessus du
seuil, comme dans 39 des 45 sujets d'entraînement. Le 3e mois est donc T0+2 :
c'est la date de détection, la fenêtre du modèle finit à la fin de ce mois.
"""
import calendar
from datetime import date

import numpy as np

HISTO = 36
BASE_MAX = 25


def _seuil(base):
    return max(1.25 * base, base + 5)


def trouver_t0(v):
    """Indices de tous les T0 (1er mois de vague), du plus ancien au plus récent."""
    out, arme, ref, bas = [], True, 0.0, 0
    for i in range(HISTO, len(v) - 2):
        if not arme:  # réarmement : 3 mois revenus sous 1,1 x la base d'alors
            bas = bas + 1 if v[i] < 1.1 * ref else 0
            if bas >= 3:
                arme = True
            continue
        base = max(v[i - HISTO:i])
        if all(x >= _seuil(base) for x in v[i:i + 3]):
            out.append(i)
            arme, ref, bas = False, base, 0
    return out


def fin_de_mois(mois, plus=0):
    """'2026-01', 2 -> date(2026, 3, 31)."""
    a, m = map(int, mois.split("-"))
    a, m = a + (m - 1 + plus) // 12, (m - 1 + plus) % 12 + 1
    return date(a, m, calendar.monthrange(a, m)[1])


def saisonnier(v, mois):
    """Vrai si le pic annuel retombe au même moment (±1 mois) 3 ans de suite avant la vague."""
    annees = {}
    for m, x in zip(mois, v):
        annees.setdefault(m[:4], []).append((x, int(m[5:])))
    pics = []
    for a in sorted(annees):
        pts = annees[a]
        if len(pts) < 12:
            continue
        x, m = max(pts)
        moy = np.mean([p[0] for p in pts])
        pics.append(m if x >= 10 and x >= 2 * moy else None)
    for a, b, c in zip(pics, pics[1:], pics[2:]):
        if None in (a, b, c):
            continue
        if all(min((p - q) % 12, (q - p) % 12) <= 1 for p, q in ((a, b), (b, c), (a, c))):
            return True
    return False


def analyser(courbe):
    """courbe = [(mois, valeur)] complète. Renvoie {t0, ...} ou {ecarte: raison}."""
    mois, v = [m for m, _ in courbe], [x for _, x in courbe]
    if not v or max(v) == 0:
        return {"ecarte": "aucun volume Google Trends"}
    vagues = trouver_t0(v)
    if not vagues:
        pic = int(np.argmax(v))
        if pic >= len(v) - 3:
            return {"ecarte": "pic dans les derniers mois, vague pas encore confirmée sur 3 mois"}
        return {"ecarte": "pas de décollage détecté (règle T0)"}
    i = vagues[-1]
    base = max(v[i - HISTO:i])
    if base >= BASE_MAX:
        return {"ecarte": f"base déjà haute avant T0 ({base:g} ≥ {BASE_MAX})", "t0": mois[i]}
    if saisonnier(v[:i], mois[:i]):
        return {"ecarte": "courbe saisonnière (pic au même moment 3 ans de suite)", "t0": mois[i]}
    avert = []
    if max(v[:i]) <= 5 and len(v) > i + 12 and np.median(v[i + 12:]) <= 5:
        avert.append("courbe quasi nulle (0-5) avant et après la vague")
    if len(v) - 1 == int(np.argmax(v)):
        avert.append("le maximum est le dernier mois : vague encore en cours")
    return {"t0": mois[i], "base": base, "vagues": [mois[k] for k in vagues],
            "fin_fenetre": fin_de_mois(mois[i], 2).isoformat(), "avertissements": avert}
