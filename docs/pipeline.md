> Document de méthode (30/11/2026). Certains fichiers cités sont des essais non versionnés ; ceux utilisés
> par le modèle sont dans `data/entrainement/`.

# Pipeline Forecastro (état au 30/11/2026)

But : prédire si un sujet food/drink qui vient de décoller sera un BUZZ (retombe) ou une TENDANCE (reste).

## Prédiction (production)
1. Courbe Google Trends web MENSUELLE, historique complet (depuis 2004).
2. Détecter T0 : premier mois où l'intérêt dépasse max(1,25 x base, base+5), base = max des 36 mois précédents (seuil figé), 3 mois consécutifs. Réarmement après 3 mois revenus sous 1,1 x base.
3. Date de détection = T0 + 2 mois (fin de ce mois). Aucune donnée après.
4. Retélécharger en HEBDO les 3 ans avant T0+2 (date de fin = T0+2). Google normalise déjà sur le pic de la fenêtre : pas de renormalisation à faire. Ne jamais couper après coup une courbe plus longue (fuite).
5. MiniRocket (aeon, 2000 kernels) + RidgeClassifierCV (class_weight balanced). Score > 0 = buzz.

## Labels (entraînement uniquement)
- Pic = max sur T0-3..T0+25 ; final = moyenne 3 mois autour de T0+22..24 ; ratio = final/pic.
- <= 20 % BUZZ ; >= 30 % TENDANCE ; entre les deux : écarté. Recul >= 24 mois requis.

## Base
base_train_sure_resume.csv / base_train_sure_courbes.csv : 45 sujets (10 buzz, 35 tendances). 13 flous dans mis_de_cote_flous.csv.
Fichiers hebdo : courbes_hebdo_T0plus2.json (y3 = 3 ans).

## Résultats
- AUC 0,97 (leave-one-out) ; ratio simple (dernières semaines / pic) = 0,95.
- Contrôle coupé à T0-5 : 0,75 ; T0-2 : 0,80 ; T0 : 0,92. Labels mélangés : 0,38.
- Test banana bread latte (T0 janv 2026) : modèle = tendance, réalité = ressemble à un buzz (montée encore en cours à T0+2).

## Pas encore validé
- Règle de label corrigée (baseline) ; labels whipped lemonade / watertok ; label par vague (bubble tea).
- Plus de buzz et de cas difficiles (objectif ~100 sujets) ; cas négatifs.
- Second modèle à T0+6 ; sources secondaires (Wikipedia) <= T0+2 ; stacking.

## Décision (30/11/2026) : source de prédiction
- Le modèle prédit uniquement à partir de Google Trends (courbe hebdo 3 ans, fin T0+2, MiniRocket + Ridge).
- Sources secondaires testées et non retenues : Media Cloud US National (45 sujets exportés dans secondary_mc_wiki.json ; 17 sujets ≤15 articles ; AUC 0,97 vs 0,95 sur 24 sujets/5 buzz, fragile), Media Cloud élargi (504), Wikipedia (10 sujets, depuis 2015-07), Reddit PullPush (instable).
- Étape temps réel prévue : un LLM de veille qui recherche et suit l'actualité des sujets prédits (contexte, cause du pic, évolution) pour confirmer ou nuancer la prédiction.
