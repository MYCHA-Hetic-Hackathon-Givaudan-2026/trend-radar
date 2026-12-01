> **À jour au 01/12/2026** : deux points de ce document ont changé. Le seuil de buzz (§4) est
> 20 % et non 10 % (voir pipeline.md). Le T0 (§3) utilisé par le code est le **1er** des 3 mois au-dessus
> du seuil, comme pour 39 des 45 sujets d'entraînement. Les fichiers du §5 ne sont pas dans ce dépôt.

# Critères de sélection des sujets (projet Forecastro, thème 3 Givaudan)

Objectif : constituer une base d'au moins **100 sujets** food & boissons, chacun avec un **T0** (date où on l'aurait repéré en temps réel) et un **verdict** (buzz ou tendance), pour entraîner un modèle qui prédit « buzz ou tendance » **à partir des seules données d'avant T0**.

## 1. Critères d'un sujet valide

1. **Lien avec Taste & Wellbeing (Givaudan)** : goût / saveur, texture, boisson, produit fonctionnel ou bien-être (fibres, protéines, sans alcool, alternatives végétales, réduction de sucre...). Exclus : entreprises, restaurants, personnes, pénuries, mèmes sans lien avec un goût ou un ingrédient.
2. **Sujet nouveau** : pas un terme qui existait déjà avec un bon volume avant le buzz (ex. cottage cheese, pistachio, mocktails posent problème : T0 non détectable).
3. **Pas saisonnier** : pas de retour annuel (pumpkin spice, bûche de Noël...).
4. **Mot-clé sans ambiguïté** : expression précise dont Google Trends et la presse ne mélangent pas d'autres sens (« pistachio », « little moons » sont ambigus).
5. **Pas un buzz de marque ou d'actualité business** (lancement produit, rachat, ex. PepsiCo-Poppi).
6. **Assez de volume sur Google Trends** : courbe web exploitable (pas « pas assez de données »), idéalement courbe YouTube aussi.
7. **T0 détectable avec la règle ci-dessous** et **au moins 24 mois de recul après T0** (T0 avant novembre 2024 si on regarde jusqu'à fin 2026). 12 mois = verdict jugé trop fragile.
8. **Verdict net** : buzz ou tendance clairement, pas d'« entre-deux » (les entre-deux sont écartés de l'entraînement).
9. **Date T0 vérifiée par recherche web** : une source confirme qu'il y a bien eu un intérêt réel à cette période (pas juste du bruit de courbe).
10. **Données disponibles avant T0** : si on utilise d'autres sources que Google (presse, Wikipedia, Reddit, YouTube), elles doivent exister avant T0, sinon le modèle ne pourra pas les utiliser en production.

## 2. Équilibre de la base

- Cible : environ **60 % buzz / 40 % tendances** (aujourd'hui très déséquilibré : 4 buzz pour 16 tendances).
- Il faut aussi des **cas négatifs** : sujets pour lesquels le détecteur se déclenche mais qui ne deviennent ni buzz ni tendance (sans eux, le modèle surestime le succès).
- Un sujet peut avoir plusieurs T0 (plusieurs vagues) : chaque vague est un cas séparé, avec son propre verdict, à condition que la courbe soit revenue près de son niveau d'avant entre deux vagues.

## 3. Règle de calcul du T0 (version « seuil strict », retenue)

Données : courbe Google Trends **« Recherche sur le Web », Monde entier, depuis 2004, valeurs mensuelles 0-100** (100 = pic de la période téléchargée).

Pour chaque mois *i* (en partant du 37e mois de la courbe) :
1. `base = max(valeurs des 36 mois précédents)`
2. `seuil = max(1,25 × base ; base + 5)`
3. Si les **3 mois consécutifs** *i*, *i+1*, *i+2* sont tous `>= seuil` → **T0 = le 3e mois (i+2)**. C'est la date de confirmation : en production on ne peut pas confirmer plus tôt.
4. Après un T0, un nouveau T0 n'est possible que si la courbe est revenue à moins de 1,1 × l'ancienne `base` pendant 3 mois (nouvelle vague).

Ce que la règle utilise : uniquement le **passé** (aucune connaissance du pic futur).
Ce qu'elle rate : les montées très lentes (version plus sensible testée : seuil `1,1 × base`, plus de détections mais plus de fausses alertes). Elle donne un T0 faux sur de petites bosses anciennes (ex. hot honey 2013).

### Point d'attention pour la production
Google normalise chaque courbe sur son propre pic. Les CSV actuels sont normalisés avec le pic de 2026, que l'on ne connaît pas en production. Pour entraîner le modèle, **re-télécharger la courbe en s'arrêtant à T0** afin d'obtenir ce que Google aurait montré à ce moment-là.

## 4. Verdict (à valider)

Après T0, sur une fenêtre de **24 mois** :
- `pic` = valeur maximale de la fenêtre (en comptant les 3 mois autour de T0)
- `niveau_final` = moyenne des 3 derniers mois de la fenêtre
- `niveau_final / pic >= 30 %` → **TENDANCE** ; `<= 10 %` → **BUZZ** ; entre les deux → écarté.

Les verdicts « classe_provisoire » des fichiers CSV viennent d'une règle antérieure (moyenne des 12 derniers mois / pic global) et sont à recalculer avec cette règle.

## 5. Fichiers fournis

- `sujets_confirmes_resume.csv` : 1 ligne par sujet (mot-clé, T0, recul en mois, statut).
- `sujets_confirmes_courbes.csv` : courbes mensuelles web et YouTube de chaque sujet, avec la colonne `periode` (avant_T0 / T0 / apres_T0).
- Statut `CONFIRME_24m` (11 sujets) : tous les critères validés. `FRAGILE_12-24m` (9 sujets) : T0 trop récent pour un verdict fiable.
