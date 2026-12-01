# Résultats — Partie 1 (collecte du 30/11/2026, analyse du 01/12/2026)

Fenêtre : **14 derniers jours** · Règle : **au moins 2 sources** pour `trends.json` · 20 sujets nouveaux max.
**Nouveau (01/12) : filtre « nouveauté »** demandé par la Partie 2 (seule une NOUVELLE vague Google Trends,
au-dessus des 3 années précédentes, l'intéresse) → les termes installés, saisonniers, les marques seules et
les catégories vagues sont écartés. **La Partie 2 lit `data/output/candidates_for_part2.json`.**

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

Aucune nouvelle collecte le 01/12 : seule l'analyse a été relancée. Le LLM (Groq, forfait gratuit) et le
contre-check Wikipédia (API Wikimedia) ne coûtent rien.

## 2. Publications par source (nettoyage du 01/12/2026)

| Source | Brutes | Gardées | Écartées (raison) |
|---|---|---|---|
| TikTok | 70 | 66 | 2 publicités, 2 textes vides |
| Instagram | 21 | 20 | 1 hashtag vide (#functionaldrink) |
| Twitter / X | 10 | 5 | 5 trop anciens (> 14 jours) |
| Food Trend Radar | 18 | 18 | — |
| Presse (RSS) | 275 | 253 | 22 trop anciens (la fenêtre de 14 jours a avancé d'un jour) |
| Reddit | 0 | 0 | accès refusé par Reddit (voir limites) |
| **Total** | **394** | **362** | |

## 3. Sujets pour la Partie 2 (`candidates_for_part2.json`) : 20

= `trends.json` (1) puis `watchlist.json` (19). `status` indique d'où vient chaque sujet.

### Retenu sur ≥ 2 sources (`trends.json`, `status: pending_google_trends`) : 1

| Sujet | Sources | Mentions | Mots-clés | Origine | Ce qui se dit |
|---|---|---|---|---|---|
| **Cloud Cake** | instagram, tiktok | 9 | cloud cake | Émirats arabes unis | Décrit comme ultra-fluffy, « cloud-like », viral ; lancé à Dubaï (Smoocho, 22 DHS, trois parfums) et à Surat (Brownie Town), prix abordable. |

### Vus sur 1 seule source (`watchlist.json`, `status: watch_single_source`) : 19

| Sujet | Source | Mentions | Mots-clés | Origine |
|---|---|---|---|---|
| Alani Winter Wonderland | instagram | 3 | alani winter wonderland | — |
| **Smugar** | news_rss | 3 | smugar | Royaume-Uni |
| **Texture-Maxxing** | news_rss | 2 | texture maxxing | Royaume-Uni |
| Vietnamese Pork Sausage Croissant | news_rss | 2 | pork sausage croissant | Vietnam, Canada |
| Candied Popcorn (Goofy's Candy Company) | tiktok | 1 | candied popcorn | — |
| Cloud Chocolate Cake | instagram | 1 | cloud chocolate cake | — |
| Grapefruit Mogu Mogu Fizzy Drink | instagram | 1 | grapefruit mogu mogu | — |
| Coca-Cola Hemp Flavor | instagram | 1 | coca-cola hemp | — |
| Red Bull Pink Mojito | tiktok | 1 | red bull pink mojito | — |
| Nello Energy Winter Colada | tiktok | 1 | nello winter colada | — |
| Carrot Button Noodles | tiktok | 1 | carrot button noodles | — |
| Mandarin Gold Rush Drink | instagram | 1 | mandarin gold rush | Europe |
| Energy Drink Meta | tiktok | 1 | energy drink meta | — |
| Quickly Benicia Mixed Bev | tiktok | 1 | quickly benicia | — |
| Striped Malted Pound Cake | news_rss | 1 | striped malted pound cake | — |
| Flamin' Hot Fritos | tiktok | 1 | flamin hot fritos | — |
| Home Alone Meal | tiktok | 1 | home alone meal | — |
| Cheesecake Factory Chicken & Waffle Skewers | tiktok | 1 | chicken waffle skewers | — |
| Panda Express Rangoon Nachos | tiktok | 1 | rangoon nachos | — |

Le contre-check Wikipédia n'a promu aucun sujet (la plupart de ces produits n'ont pas de page Wikipédia).

**À vérifier en priorité (signal faible ou douteux)** :
- *Home Alone Meal* : menu McDonald's de Noël (le texte parle de « holiday meals ») → probablement **saisonnier**, classé « nouveau » par le LLM.
- *Energy Drink Meta* (un seul post vague) et *Quickly Benicia Mixed Bev* (promo d'une seule boutique) : sujets faibles.
- *Red Bull Pink Mojito* : le post parle surtout de la boisson **ICE** Pink Mojito, comparée à Red Bull.
- *Alani Winter Wonderland* et *Nello Energy Winter Colada* : nouvelles saveurs d'hiver (éditions limitées).

## 4. Sujets écartés (`trends_rejected.json`) : 16

### Pas une tendance nouvelle (`exclusion_reason`) : 8

| Sujet | Raison d'exclusion |
|---|---|
| Tiramisu | terme installé : connu depuis longtemps (filtre Python) |
| Hot Chocolate | terme installé : connu depuis longtemps (filtre Python) |
| Sourdough | terme installé : connu depuis longtemps (filtre Python) |
| Macaroni and Cheese | terme installé : produit connu depuis longtemps, pas de nouveauté récente (LLM) |
| Peppermint-Bark Rice Krispies Treats | saisonnier : lié à « peppermint » (filtre Python) |
| Gingerbread Swirl Cookies | saisonnier : lié à « gingerbread » (filtre Python) |
| Thanksgiving Side Dishes | saisonnier : lié à « thanksgiving » (filtre Python) |
| Sam's Club Holiday Sundae | saisonnier : lié à « holiday » (filtre Python) |

### Nouveaux mais au-delà du maximum de 20 (signal plus faible que ceux gardés) : 8

Panda Express Triple Chocolate Rangoons, Krispy Kreme Rudolph Donut, Sugar Cookie Latte, Lasagna Dumplings,
Banana Trend 2026, Seafood Boil Trend, Beef Shawarma Soup, Cadbury Pistachio Slab (1 mention chacun).

### Comparaison avec l'analyse du 30/11 (sans filtre)

| Sujet du 30/11 | Devenu le 01/12 |
|---|---|
| Cloud Cake | ✅ toujours retenu (2 sources) |
| Tiramisu, Hot Chocolate | ❌ écartés : terme installé |
| Matcha | ❌ non proposé (le LLM l'a classé installé ; filtre Python prêt aussi) |
| Pumpkin Pie, Peppermint Bark | ❌ écartés / non proposés : saisonniers |
| Smugar, Texture-Maxxing | 👀 watchlist (toujours 1 seule source : la presse) |
| Red Bull | ❌ non proposé seul (marque) ; « Red Bull Pink Mojito » en watchlist |
| Dubai Chocolate | ❌ non proposé : les 3 articles en parlent comme d'une mode **passée** (« after the Dubai chocolate craze, SMUGAR… ») ; c'est Smugar et le Cadbury Pistachio Slab qui ressortent. Pas ajouté à la main (aucune tendance inventée). |

## 5. Enrichissement (`python enrich.py`)

`ce_qui_se_dit` et `origine` ajoutés aux 20 sujets ; vérifié automatiquement : mêmes sujets, champs existants
identiques à la sauvegarde, aucun pseudo, aucun nom de personne (contrôle LLM), régions présentes dans les textes.
1 seul sujet sans résumé utile (Energy Drink Meta : « Pas assez d'informations »).

Correction du 01/12 : « Dubai » dans « Dubai chocolate » n'est plus pris pour l'origine d'un autre sujet
(liste `REGION_PRODUCT_NAMES` dans `enrich.py`) → Smugar : Royaume-Uni seulement.

## 6. Limites

- **Un seul sujet sur 2 sources** : le filtre « nouveauté » enlève les sujets les plus cités (classiques,
  saisonniers). Les sujets nouveaux sont surtout vus sur une seule plateforme : la Partie 2 doit lire
  `candidates_for_part2.json` (20 sujets), pas seulement `trends.json` (1 sujet).
- **Fin novembre = saison des fêtes** : beaucoup de nouveautés sont des éditions limitées d'hiver/Noël. Le filtre
  Python ne voit que le nom et les mots-clés (ex. « Home Alone Meal » passe). La Partie 2 tranchera avec Google Trends.
- **Le LLM n'est pas déterministe** : d'une exécution à l'autre, la liste change un peu (ex. Dubai Chocolate
  présent le 30/11, absent le 01/12). Les propositions du LLM sont maintenant sauvegardées
  (`data/processed/llm_proposals.json`) : `python analyze.py --reuse-llm` refait la vérification sans le rappeler.
- **Lots vides** : le LLM renvoie parfois un lot vide ; le script réessaie puis coupe le lot en deux.
- **Twitter** : 1 recherche sur 6 a répondu. **Reddit** bloque l'accès anonyme (non contourné).
- **Groq gratuit** : 8 000 tokens/minute → analyse ~8 min, enrichissement ~10 min.
- **Popularité ≠ croissance** : c'est la courbe Google Trends de la Partie 2 qui tranche.
- **CGU** : TikTok, Instagram et X interdisent le scraping ; collecte limitée et ponctuelle (POC de recherche).
- **RGPD** : aucun pseudo ni nom de personne dans les données nettoyées et les résumés ; liens TikTok/X sans pseudo.
