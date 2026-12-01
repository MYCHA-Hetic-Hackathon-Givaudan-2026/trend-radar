"""MiniRocket + Ridge : buzz (score > 0) ou tendance. Courbe hebdo 3 ans, fin T0+2.

`python -m forecastro.prediction.modele` refait le leave-one-out et sauvegarde le modèle.
"""
import json

import joblib
import numpy as np
import pandas as pd
from aeon.transformations.collection.convolution_based import MiniRocket
from sklearn.linear_model import RidgeClassifierCV
from sklearn.metrics import roc_auc_score

from forecastro.chemins import ENTRAINEMENT, MODELES

FICHIER = MODELES / "forecastro.joblib"
RAPPORT = MODELES / "rapport.md"
LONGUEUR = 156


def preparer(v):
    v = np.array([0 if x is None else x for x in v], float)
    v = np.nan_to_num(v)[-LONGUEUR:]
    v = np.r_[np.zeros(LONGUEUR - len(v)), v]
    if v.max() <= 0:
        raise ValueError("courbe hebdo entièrement nulle : pas de prédiction")
    return (v * 100 / v.max()).astype(np.float32)


def donnees():
    r = pd.read_csv(ENTRAINEMENT / "base_train_sure_resume.csv", encoding="utf-8-sig")
    y3 = json.loads((ENTRAINEMENT / "courbes_hebdo_T0plus2.json").read_text())["y3"]
    X = np.stack([preparer(y3[m]["v"]) for m in r.mot_cle])[:, None, :]
    return r.mot_cle.tolist(), X, (r.verdict == "BUZZ").astype(int).to_numpy()


class Modele:
    def __init__(self, graine=0):
        self.graine = graine

    def entrainer(self, X, y):
        self.rocket = MiniRocket(n_kernels=2000, random_state=self.graine)
        A = self.rocket.fit_transform(X)
        self.mu, self.sd = A.mean(0), A.std(0)
        self.sd[self.sd == 0] = 1
        self.ridge = RidgeClassifierCV(alphas=np.logspace(-1, 4, 12), class_weight="balanced")
        self.ridge.fit((A - self.mu) / self.sd, y)
        return self

    def scores(self, X):
        return self.ridge.decision_function((self.rocket.transform(X) - self.mu) / self.sd)

    def predire(self, v):
        s = float(self.scores(preparer(v)[None, None, :])[0])
        return {"label": "buzz" if s > 0 else "tendance", "score": round(s, 3)}


def leave_one_out(X, y, graine=0):
    s = np.zeros(len(y))
    for i in range(len(y)):
        tr = np.arange(len(y)) != i
        s[i] = Modele(graine).entrainer(X[tr], y[tr]).scores(X[i:i + 1])[0]
    return s


def charger():
    return joblib.load(FICHIER)["modele"]


def main():
    mots, X, y = donnees()
    s = leave_one_out(X, y)
    auc = roc_auc_score(y, s)
    faux = [f"{m} ({'BUZZ' if t else 'TENDANCE'}, score {x:+.2f})"
            for m, t, x in zip(mots, y, s) if (x > 0) != t]
    # Pickle stable même lancé par `python -m` : la classe vient du module importé.
    from forecastro.prediction.modele import Modele as M
    joblib.dump({"modele": M().entrainer(X, y), "auc_loo": auc, "n": len(y)}, FICHIER)
    txt = (f"# Modèle Forecastro\n\n- {len(y)} sujets ({y.sum()} buzz, {(1 - y).sum()} tendances)\n"
           f"- AUC leave-one-out : {auc:.3f}\n- Buzz retrouvés : {((s > 0) & (y == 1)).sum()}/{y.sum()}\n"
           f"- Erreurs : {', '.join(faux)}\n")
    RAPPORT.write_text(txt)
    print(txt)


if __name__ == "__main__":
    main()
