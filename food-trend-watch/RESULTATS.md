# Résultats — Partie 1 (collecte du 30/11/2026)

Fenêtre : **14 derniers jours** · Règle : **au moins 2 sources** par tendance · 20 tendances max.

## 1. Coût réel (relevé sur le compte Apify)

| Source | Collecte 1 (essai) | Collecte 2 (finale) | Total |
|---|---|---|---|
| Food Trend Radar | 0,135 $ | 0,185 $ | **0,320 $** |
| TikTok | 0,226 $ | 0,351 $ | **0,577 $** |
| Twitter / X | — | 0,024 $ | **0,024 $** |
| Instagram | — | 0,057 $ | **0,057 $** |
| Presse (RSS) | — | gratuit | **0 $** |
| Reddit | — | gratuit (bloqué) | **0 $** |
| **Total projet** | | | **0,978 $ / 1,50 $** |

Le LLM (Groq, forfait gratuit) et le contre-check Wikipédia (API Wikimedia) ne coûtent rien.

## 2. Publications par source

| Source | Brutes | Gardées | Écartées (raison) |
|---|---|---|---|
| TikTok | 70 | 66 | 2 publicités, 2 textes vides |
| Instagram | 21 | 20 | 1 hashtag vide (#functionaldrink) |
| Twitter / X | 10 | 5 | 5 trop anciens (> 14 jours) |
| Food Trend Radar | 18 | 18 | — |
| Presse (RSS) | 275 | 264 | 11 trop anciens |
| Reddit | 0 | 0 | accès refusé par Reddit (voir limites) |
| **Total** | **394** | **373** | |

Presse = Eater, Bon Appétit, Food & Wine et Serious Eats (via Google News, car leurs flux RSS
publics n'existent plus), plus Google News sur « food trend », « viral drink », « new food product ».

## 3. Tendances retenues (`data/output/trends.json`) : 6

| Tendance | Sources | Mentions | Mots-clés Google Trends |
|---|---|---|---|
| Cloud Cake | instagram, tiktok | 10 | cloud cake |
| Tiramisu | food_trend_radar, news_rss | 3 | tiramisu |
| Pumpkin Pie | news_rss, wikipedia_check (+98,7 %) | 3 | pumpkin pie |
| Hot Chocolate | food_trend_radar, tiktok | 2 | hot chocolate |
| Matcha | instagram, news_rss | 2 | matcha |
| Peppermint Bark Treats | news_rss, wikipedia_check (+36,3 %) | 2 | peppermint bark |

## 4. Watchlist — vues sur 1 seule source (`data/output/watchlist.json`) : 14

| Tendance | Source | Mentions | Contre-check Wikipédia |
|---|---|---|---|
| Red Bull | tiktok | 3 | −17,0 % (pas de hausse) |
| Smugar | news_rss | 3 | pas de page Wikipédia |
| Dubai Chocolate | news_rss | 3 | −18,2 % (pas de hausse) |
| Texture-Maxxing | news_rss | 3 | pas de page Wikipédia |
| Hibiscus Lime Drink | news_rss | 2 | pas de page Wikipédia |
| Chocolate Chip Cookie | news_rss | 1 | −0,8 % (pas de hausse) |
| Macaroni and Cheese | food_trend_radar | 1 | non appliqué (déjà Wikipédia) |
| Turducken | food_trend_radar | 1 | non appliqué (déjà Wikipédia) |
| Snail Porridge | food_trend_radar | 1 | non appliqué (déjà Wikipédia) |
| Hot Pot | food_trend_radar | 1 | non appliqué (déjà Wikipédia) |
| Suckling Pig | food_trend_radar | 1 | non appliqué (déjà Wikipédia) |
| Tamale | food_trend_radar | 1 | non appliqué (déjà Wikipédia) |
| Sourdough | food_trend_radar | 1 | non appliqué (déjà Wikipédia) |
| White Chocolate | food_trend_radar | 1 | non appliqué (déjà Wikipédia) |

## 5. Tendances rejetées (`data/output/trends_rejected.json`) : 0

Les 20 tendances proposées par le LLM avaient toutes au moins une preuve réelle :
6 ont 2 sources (retenues), 14 n'en ont qu'une (watchlist). Aucune preuve inventée détectée.
(Lors de la collecte précédente, 10 tendances avaient été rejetées pour « 1 seule source ».)

## 6. Enrichissement pour Forecastro (`python enrich.py`)

Deux champs **nouveaux et optionnels** ajoutés aux 6 tendances retenues et aux 14 de la watchlist,
sans nouvelle collecte ni nouvelle détection. Vérifié automatiquement : toujours **6** et **14**
tendances, champs existants **identiques** à la sauvegarde (`*_backup.json`).

| Tendance | Sources | Ce qui se dit | Origine |
|---|---|---|---|
| Cloud Cake | instagram, tiktok | Sur les réseaux sociaux, le Cloud Cake est présenté comme un dessert viral, très doux, aérien et moelleux, souvent décrit comme « soft et fluffy » ou « dreamy », disponible en plusieurs parfums (classique, fraise, mangue) à partir de 22 DHS à Dubaï. Des boutiques comme Smoocho à Dubaï ou Brownie Town à Surat annoncent son lancement et invitent les internautes à commander via DM, le qualifiant de tendance incontournable et abordable. | langues : en · régions : Émirats arabes unis |
| Tiramisu | food_trend_radar, news_rss | La presse décrit le tiramisu sous forme de cookies « grown‑up » et peu sucré, agrémentés de mascarpone, d'espresso et de cacao, et propose également une version « rich and creamy » du dessert. | langues : en · régions : aucune |
| Pumpkin Pie | news_rss, wikipedia_check | Serious Eats compare les fameuses tartes à la citrouille de Costco et Sam's Club, en soulignant qu'une d'elles a un net avantage. L'article « 11 Thanksgiving Desserts That Give Pumpkin Pie a Run for Its Money » place la tarte à la citrouille comme référence incontournable du dessert de Thanksgiving, en la confrontant à d'autres douceurs. | langues : en · régions : aucune |
| Hot Chocolate | food_trend_radar, tiktok | Sur TikTok, le #hotchocolate est présenté comme une boisson d'hiver tendance, invitant les utilisateurs à partager leur préférence. | langues : en · régions : aucune |
| Matcha | instagram, news_rss | Sur Instagram, les internautes affichent leur engouement pour le matcha, le qualifiant de « dans mes veines » avec un emoji thé et les hashtags #matcha #matchalover. La presse cite le matcha comme une tendance passée, le mentionnant aux côtés du « Dubai chocolate » avant d'annoncer le « smugar » comme la tendance alimentaire de 2027. | langues : en · régions : aucune |
| Peppermint Bark Treats | news_rss, wikipedia_check | La presse décrit les Peppermint‑Bark Rice Krispies Treats comme le « ultime » snack sans cuisson, idéal pour les fêtes de dernière minute, et les cite parmi les nouvelles recettes de biscuits de Noël 2026. | langues : en · régions : aucune |

Watchlist : régions trouvées pour Smugar (Royaume-Uni, « Brits »), Dubai Chocolate (Émirats arabes
unis) et Texture-Maxxing (Royaume-Uni, « in the UK ») ; les 8 tendances dont la seule preuve est une
statistique Food Trend Radar ont « Pas assez d'informations » (aucun texte qui dit comment on en parle).

**Garde-fous de `enrich.py`** (problèmes réellement rencontrés puis corrigés) :
- le LLM avait écrit « en Inde » pour le Cloud Cake (déduit d'un post en hindi-anglais, aucun texte ne
  cite l'Inde) → tout pays du résumé absent des textes fait refaire le résumé ;
- « Dubai » dans « Dubai chocolate » était compté comme origine du Matcha → les noms des autres
  tendances sont retirés avant de chercher les régions ;
- un résumé citait l'auteur d'un article → contrôle des noms de personnes par un 2e appel au LLM ;
- le LLM attribuait au Matcha / Dubai chocolate le « tendance 2027 » du Smugar → consigne « sujet
  principal » + réflexion « medium ».

**Limites de l'enrichissement** : toutes les langues détectées sont `en` (nos requêtes étaient en
anglais) ; les régions ne couvrent que les pays/régions du dictionnaire (une ville comme « Surat »
n'est pas convertie en pays) ; le contrôle des noms de personnes repose sur le LLM, il n'est donc pas
garanti à 100 %.

## 7. Limites

- **Saisonnalité** : Pumpkin Pie, Peppermint Bark et Hot Chocolate montent chaque année fin novembre
  (Thanksgiving, fêtes). Ce sont de vrais signaux, mais pas forcément des tendances nouvelles :
  la Partie 2 doit comparer avec les années précédentes dans Google Trends.
- **Twitter** : seule 1 recherche sur 6 a renvoyé des tweets (10 au total, 5 récents).
  Signal faible ; non relancé pour respecter la règle « --force seulement pour TikTok et Food Trend Radar ».
- **Reddit** : Reddit bloque l'accès anonyme (403 sur l'API JSON, 404/429 sur les flux RSS).
  Collecte légale possible seulement avec une appli Reddit (compte gratuit, OAuth). Non contourné.
- **Wikimedia** a parfois limité nos requêtes (429) : le script attend puis réessaie.
- **Groq gratuit** : 8 000 tokens/minute → l'analyse se fait en 5 lots + 1 fusion (~7 min).
  Le LLM n'est pas déterministe : deux exécutions peuvent donner des listes un peu différentes
  (ex. 5 puis 6 tendances retenues sur les mêmes données).
- **Descriptions** : rédigées par le LLM, non vérifiées (ex. « Smugar »). Les sources, mentions et
  preuves, elles, sont recalculées en Python.
- **TikTok** : filtre « 7 derniers jours » (pas d'option 14 jours chez TikTok).
- **Popularité ≠ croissance** : les vues et likes ne prouvent pas une hausse ; c'est la Partie 2 qui valide.
- **CGU** : TikTok, Instagram et X interdisent le scraping ; collecte limitée et ponctuelle pour un POC de recherche.
- **RGPD** : aucun pseudo ni nom de compte dans les données nettoyées (vérifié automatiquement sur
  191 pseudos/noms d'auteurs : aucun présent, hors mots courants ou noms de marques comme « ruffles »).
  Les liens TikTok et X sont réécrits sans pseudo.
