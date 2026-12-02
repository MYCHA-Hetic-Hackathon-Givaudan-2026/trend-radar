# Base de données Forecastro (PostgreSQL)

Ce document décrit comment ranger **toutes** les données du projet dans PostgreSQL, table par
table et champ par champ. Il s'adresse à l'équipe tech qui crée la base, à l'équipe data qui la
remplit, et à l'assistant ASTRA qui l'interroge.

Le schéma prêt à exécuter est [`db/schema.sql`](../db/schema.sql). Il a été testé sur
PostgreSQL 16 : installation, refus des données incohérentes, vues, et droits du rôle d'ASTRA.

**Sommaire** : [1. Principes](#1-principes) · [2. Vue d'ensemble](#2-vue-densemble) ·
[3. Les tables](#3-les-tables) · [4. Les vues](#4-les-vues) ·
[5. D'où vient chaque donnée](#5-doù-vient-chaque-donnée) · [6. ASTRA](#6-astra) ·
[7. Installer](#7-installer) · [8. Limites](#8-limites)

---

## 1. Principes

| Principe | Comment il est appliqué |
|---|---|
| **Ne rien perdre** | Chaque veille garde la réponse complète de l'API (`veilles.resultat`). Les données brutes sont aussi rangées : chaque vidéo, Reel, tweet et commentaire collecté (`contenus`). |
| **Ne rien écraser** | Une nouvelle prédiction ou une nouvelle veille ajoute une ligne. L'ancienne reste : c'est l'historique. |
| **Un chiffre par ligne** | Les KPI sont rangés un par ligne (`kpis`), pour que « quel sujet a le plus de… » soit une requête simple. |
| **Données cohérentes** | Des contraintes refusent les erreurs : un buzz avec un score négatif, deux prédictions actives pour un même sujet, un indicateur inconnu, un commentaire sans vidéo. |
| **Pas de donnée personnelle** | Aucun nom ni identifiant d'auteur. Les `@pseudos` sont remplacés par `@…` dans les textes. |
| **ASTRA en lecture seule** | ASTRA n'accède qu'aux vues `v_…` et à la table `indicateurs`, avec un rôle qui ne peut rien modifier. |

Vocabulaire :

| Mot | Sens |
|---|---|
| Sujet | Un aliment ou une boisson étudié, ex. `dot cake` |
| Prédiction | Le verdict du modèle : buzz (l'intérêt va retomber) ou tendance (il va durer) |
| T0 | Le mois où les recherches Google ont décollé |
| Veille | Une collecte sur les réseaux pour un sujet, à une date donnée |
| KPI | Un chiffre calculé à partir d'une veille |
| Contenu | Une vidéo, un Reel, un tweet ou un commentaire collecté |

## 2. Vue d'ensemble

```mermaid
erDiagram
    sujets ||--o{ predictions : "a"
    sujets ||--o{ veilles : "a"
    sujets ||--o{ series_google : "a"
    sujets ||--o{ contenus : "a"
    sujets |o--o{ detections : "issu de"
    predictions |o--o{ series_google : "calculée avec"
    veilles ||--o{ kpis : "contient"
    veilles ||--o{ regions : "contient"
    veilles ||--o{ manquants : "contient"
    veilles ||--o{ top_videos : "contient"
    veilles ||--o{ mesures : "relève"
    veilles |o--o{ collectes : "a coûté"
    indicateurs ||--o{ kpis : "définit"
    contenus ||--o{ mesures : "a"
    contenus ||--o{ etiquettes : "a"
    contenus |o--o{ contenus : "commente"
    contenus ||--o{ top_videos : "figure dans"
    veilles ||--o{ etiquettes : "classe"
```

Les 16 tables, en 4 groupes :

| Groupe | Tables | Rôle |
|---|---|---|
| Sujets et verdicts | `sujets`, `detections`, `predictions`, `ecartes`, `series_google` | Qui on suit, d'où il vient, ce que le modèle en dit |
| Veille | `veilles`, `indicateurs`, `kpis`, `regions`, `manquants` | Ce qui se passe à chaque relevé |
| Contenus | `contenus`, `mesures`, `etiquettes`, `top_videos` | Chaque vidéo, Reel, tweet, commentaire, et ses chiffres |
| Journal | `collectes`, `cycles` | Budget dépensé, cycles du lundi et du jeudi |

Les **identifiants** (`id`) sont créés par la base. Les **dates** sans heure sont des jours en UTC ;
les champs `…_le` de type `timestamptz` gardent l'heure et le fuseau.

## 3. Les tables

Dans chaque tableau : **obligatoire** = la base refuse une ligne sans ce champ.

### 3.1 `sujets` : un aliment ou une boisson

**Une ligne = un sujet.** C'est la table centrale : presque toutes les autres y renvoient.

| Champ | Type | Obligatoire | Sens | Exemple |
|---|---|---|---|---|
| `id` | entier | oui | Identifiant créé par la base | `2` |
| `mot` | texte | oui | Mot-clé affiché, en minuscules | `dot cake` |
| `cle` | texte, **unique** | oui | Version sans accent ni espace : `Dot-Cake` et `dot cake` donnent la même clé | `dot_cake` |
| `categorie` | `food` ou `beverage` | oui | Aliment ou boisson | `food` |
| `suivi` | vrai / faux | oui | Vrai si un utilisateur suit le sujet : sa veille est refaite le lundi et le jeudi | `true` |
| `suivi_depuis` | date et heure | non | Début du suivi (vide si non suivi) | `2026-12-01 10:00+00` |
| `detecte_le` | date | oui | Jour de la première prédiction | `2026-12-01` |
| `cree_le` | date et heure | oui | Création de la ligne (automatique) | |

Règles : `cle` ne contient que `a-z`, `0-9` et `_` ; `suivi_depuis` est vide si `suivi` est faux.

### 3.2 `detections` : les mots proposés par la détection du lundi

**Une ligne = un sujet proposé par une analyse de `food-trend-watch`**, qu'il soit gardé ou écarté.
On garde les écartés : ils expliquent pourquoi un mot n'a pas été envoyé à Forecastro.

| Champ | Type | Obligatoire | Sens | Exemple |
|---|---|---|---|---|
| `id` | entier | oui | Identifiant | |
| `analyse_le` | date et heure | oui | Date de l'analyse (`detected_at`) | `2026-12-01 13:59+00` |
| `nom` | texte | oui | Nom du sujet (`name`) | `Cloud Cake` |
| `categorie` | `food` / `beverage` | non | Catégorie | `food` |
| `description` | texte | non | Courte description, tirée des publications | |
| `raison` | texte | non | Pourquoi il ressort (`reason`) | |
| `mots_cles` | liste de textes | oui | Mots-clés Google Trends ; le 1er est envoyé à Forecastro | `{cloud cake}` |
| `mots_cles_youtube` | liste de textes | oui | Mots-clés YouTube | `{cloud cake recipe}` |
| `sources` | liste de textes | oui | Plateformes où il a été vu | `{instagram,tiktok}` |
| `nb_sources` | entier | non | Nombre de plateformes | `2` |
| `nb_mentions` | entier | non | Nombre de publications | `9` |
| `statut` | texte | oui | `pending_google_trends` (≥ 2 sources), `watch_single_source` (1 source), `rejected` (écarté) | |
| `raison_rejet` | texte | non | Raison générale d'un rejet | `pas une tendance nouvelle…` |
| `raison_exclusion` | texte | non | Détail : terme installé, saisonnier, marque, générique, mot-clé inutilisable | `marque : « red bull »…` |
| `ce_qui_se_dit` | texte | non | Résumé en 2 phrases, écrit par un LLM à partir des seules publications | |
| `origine` | JSON | non | Langues et pays cités : `{"langues": [...], "regions": [...]}` | |
| `preuves_urls` | liste de textes | oui | Liens des publications | |
| `envoye_forecastro` | vrai / faux | oui | Vrai si le mot a été envoyé à `POST /cycle/lundi` | |
| `sujet_id` | entier → `sujets` | non | Sujet Forecastro, une fois prédit | |

### 3.3 `predictions` : le verdict du modèle

**Une ligne = un calcul de prédiction.** Si on recalcule (`refaire`), l'ancienne ligne passe à
`active = false` et la nouvelle devient active : on voit si le verdict a changé.

| Champ | Type | Obligatoire | Sens | Exemple |
|---|---|---|---|---|
| `id` | entier | oui | Identifiant | |
| `sujet_id` | entier → `sujets` | oui | Le sujet | |
| `calcule_le` | date et heure | oui | Moment du calcul | |
| `label` | `buzz` ou `tendance` | oui | Le verdict | `buzz` |
| `score` | décimal | oui | Sortie du modèle : positif = buzz, négatif = tendance, proche de 0 = verdict serré. **Pas une probabilité** | `0.147` |
| `t0` | date (1er du mois) | oui | Mois du décollage | `2026-05-01` |
| `fin_fenetre` | date | oui | Dernier jour de courbe lu par le modèle (fin du 2e mois après T0) | `2026-07-31` |
| `avertissements` | liste de textes | oui | Réserves sur la courbe (souvent vide) | `{}` |
| `modele` | texte | oui | Modèle utilisé | `MiniRocket + Ridge` |
| `active` | vrai / faux | oui | La prédiction en vigueur | `true` |

Règles : une seule prédiction active par sujet ; `label` doit correspondre au signe de `score` ;
`t0` est un 1er du mois ; `fin_fenetre` est après `t0`.

### 3.4 `ecartes` : les mots que Forecastro refuse de juger

**Une ligne = un refus, un jour donné.** Un mot peut être réessayé plus tard : on garde chaque refus.

| Champ | Type | Obligatoire | Sens | Exemple |
|---|---|---|---|---|
| `id` | entier | oui | Identifiant | |
| `mot` | texte | oui | Le mot | `cloud cake` |
| `cle` | texte | oui | Sa clé | `cloud_cake` |
| `raison` | texte | oui | Pourquoi | `base déjà haute avant T0 (37 ≥ 25)` |
| `ecarte_le` | date | oui | Jour du refus | |

Raisons possibles : aucun volume Google Trends ; pas de décollage détecté ; vague pas encore
confirmée ; base déjà haute ; courbe saisonnière ; nom de marque.

### 3.5 `series_google` : les courbes de recherche

**Une ligne = un point d'une courbe Google Trends** (un mois, une semaine ou un jour). On garde les
courbes pour pouvoir les afficher et expliquer un verdict.

| Champ | Type | Obligatoire | Sens | Exemple |
|---|---|---|---|---|
| `id` | entier | oui | Identifiant | |
| `sujet_id` | entier → `sujets` | oui | Le sujet | |
| `granularite` | `mois`, `semaine`, `jour` | oui | Pas de la courbe | `mois` |
| `periode` | texte | oui | Période demandée à Google | `2004-01-01 2026-12-01` |
| `telecharge_le` | date | oui | Jour du téléchargement | |
| `point` | date | oui | Date du point | `2026-06-01` |
| `valeur` | décimal, 0 à 100 | oui | Intérêt : 100 = maximum de la période téléchargée | `100` |
| `partiel` | vrai / faux | oui | Point pas encore terminé | `false` |
| `prediction_id` | entier → `predictions` | non | Prédiction calculée avec cette courbe | |

**Attention :** Google remet chaque courbe à l'échelle de sa propre période. On ne compare que
des points d'un **même** téléchargement (même `periode` et même `telecharge_le`).

### 3.6 `veilles` : un relevé des réseaux

**Une ligne = une veille d'un sujet**, à une date et dans un mode.

| Champ | Type | Obligatoire | Sens | Exemple |
|---|---|---|---|---|
| `id` | entier | oui | Identifiant | |
| `sujet_id` | entier → `sujets` | oui | Le sujet | |
| `releve_le` | date | oui | Jour de la collecte (UTC) | `2026-12-01` |
| `mode` | `standard` ou `large` | oui | Volume collecté | `large` |
| `cout_apify_usd` | décimal | non | Coût réel des collectes Apify | `0.443` |
| `resultat` | JSON | oui | **La réponse complète de `GET /resultat`** pour ce relevé | |
| `cree_le` | date et heure | oui | Enregistrement (automatique) | |

Règle : une seule veille par sujet, par jour et par mode.
Le champ `resultat` est la garantie qu'aucune donnée de l'API n'est perdue, même si un champ
nouveau apparaît un jour sans colonne prévue.

### 3.7 `indicateurs` : la liste des KPI

**Une ligne = un KPI possible.** Cette table est remplie par `schema.sql`. C'est elle qui dit à
ASTRA **ce qu'il sait mesurer** et à quelle question chaque mesure répond.

| Champ | Type | Sens |
|---|---|---|
| `code` | texte, clé | `source.nom`, ex. `youtube_commentaires.part_positifs_6m` |
| `source` | texte | `google_trends`, `tiktok`, `instagram`, `youtube`, `youtube_commentaires`, `x` |
| `nom` | texte | Nom du champ dans le JSON de l'API |
| `libelle` | texte | Nom en français |
| `unite` | `nombre`, `part`, `indice` | `part` = entre 0 et 1 (0,18 = 18 %) ; `indice` = intérêt Google de 0 à 100 |
| `periode_jours` | entier | Durée de chaque période comparée |
| `question` | texte | La question à laquelle ce KPI répond |
| `limites` | texte | Ce qu'il faut savoir avant de le citer |

Les 11 indicateurs :

| Code | Unité | Période | Répond à |
|---|---|---|---|
| `google_trends.interet_moyen_3j` | indice | 3 j | Les recherches Google montent-elles en ce moment ? |
| `tiktok.vues_nouvelles_videos_7j` | nombre | 7 j | Combien de vues font les nouvelles vidéos TikTok ? |
| `tiktok.part_vues_top_video` | part | 7 j | L'intérêt tient-il à une seule vidéo virale ? |
| `tiktok.taux_enregistrement` | part | 7 j | Les gens gardent-ils la vidéo pour refaire la recette ? |
| `instagram.reels_populaires_90j` | nombre | 90 j | Le sujet se renouvelle-t-il sur Instagram ? |
| `instagram.part_reels_recents_90j` | part | 90 j | Les Reels qui marchent sont-ils récents ? |
| `youtube.taux_engagement_6m` | part | 182 j | Les vidéos YouTube font-elles réagir ? |
| `youtube_commentaires.part_positifs_6m` | part | 182 j | Les gens aiment-ils ce sujet ? |
| `youtube_commentaires.part_negatifs_6m` | part | 182 j | Les gens critiquent-ils ce sujet ? |
| `youtube_commentaires.part_intention_6m` | part | 182 j | Les gens veulent-ils l'essayer ? |
| `x.part_avis` | part | 7 j | Parle-t-on du sujet par expérience ou par actualité ? |

Pour ajouter un KPI : une ligne ici, puis l'API peut l'écrire dans `kpis`.

### 3.8 `kpis` : les chiffres d'une veille

**Une ligne = un KPI d'une veille.** Un KPI qui n'a pas pu être calculé **n'a pas de ligne** :
sa raison est dans `manquants`. On ne met jamais `0` à la place.

| Champ | Type | Obligatoire | Sens | Exemple |
|---|---|---|---|---|
| `veille_id` | entier → `veilles` | oui | La veille | |
| `indicateur` | texte → `indicateurs` | oui | Le KPI | `youtube_commentaires.part_positifs_6m` |
| `valeur` | décimal | oui | Valeur de la période récente, dans l'unité de l'indicateur | `0.08` |
| `valeur_avant` | décimal | non | Même mesure, période précédente de même durée | `0.175` |
| `variation` | décimal | non | Pour les nombres et indices : évolution relative (0,125 = +12,5 %) | |
| `variation_pts` | décimal | non | Pour les parts : écart en points, **déjà sur 100** | `-9.5` |
| `n` | entier | non | Taille de l'échantillon, période récente | `100` |
| `n_precedent` | entier | non | Taille de l'échantillon, période d'avant | `97` |
| `comparaison` | texte | non | Les deux périodes, en toutes lettres | |
| `attention` | texte | non | Piège de lecture propre à cette veille | |

Règles : une seule ligne par veille et par KPI ; jamais `variation` et `variation_pts` ensemble.
Pour TikTok, les champs `n` et `n_precedent` du bloc s'appliquent à ses 3 KPI.

### 3.9 `regions` : les pays où l'on cherche le sujet

**Une ligne = un pays dans une veille.**

| Champ | Type | Obligatoire | Sens | Exemple |
|---|---|---|---|---|
| `veille_id` | entier → `veilles` | oui | La veille | |
| `iso` | 2 lettres majuscules | oui | Code pays ISO 3166-1, fourni par Google | `GB` |
| `pays` | texte | oui | Nom renvoyé par Google (en anglais) | `United Kingdom` |
| `interet` | entier, 1 à 100 | oui | 100 = pays où le sujet pèse le plus. **Relatif, pas un nombre de recherches** | `100` |
| `rang` | entier | oui | 1 = premier pays | `1` |
| `periode` | texte | oui | `3 mois` par défaut ; `12 mois` si 3 mois avaient trop peu de recherches | `3 mois` |

Un pays absent n'a pas assez de recherches pour être classé.

### 3.10 `contenus` : chaque vidéo, Reel, tweet et commentaire

**Une ligne = un contenu collecté**, une seule fois par sujet même s'il revient à chaque veille.
Ses chiffres (vues, likes…) changent : ils sont dans `mesures`.

| Champ | Type | Obligatoire | Sens | Exemple |
|---|---|---|---|---|
| `id` | entier | oui | Identifiant | |
| `sujet_id` | entier → `sujets` | oui | Le sujet | |
| `plateforme` | `tiktok`, `instagram`, `youtube`, `x` | oui | Où il a été publié | `youtube` |
| `type` | `video`, `reel`, `tweet`, `commentaire` | oui | Nature | `video` |
| `id_externe` | texte | oui | Identifiant sur la plateforme (pour un commentaire YouTube : empreinte vidéo + date + texte) | `G20oGtkLHs8` |
| `parent_id` | entier → `contenus` | pour un commentaire | La vidéo commentée | |
| `url` | texte (`https://`) | non | Lien | |
| `titre` | texte | non | Titre (vidéos YouTube) | |
| `texte` | texte | non | Légende, tweet ou commentaire, **anonymisé** | `@… too sweet` |
| `langue` | texte | non | Langue indiquée par la plateforme | `en` |
| `publie_le` | date et heure | non | Publication | |
| `duree_s` | entier | non | Durée en secondes (vidéos) | `48` |
| `premiere_collecte` | date | oui | Première fois qu'on l'a collecté | |

Règles : unique par sujet, plateforme et identifiant ; un commentaire a toujours une vidéo parente,
et seulement lui. **Jamais** de nom, pseudo ou identifiant d'auteur.

### 3.11 `mesures` : les chiffres d'un contenu à chaque veille

**Une ligne = un contenu vu lors d'une veille.** Avec deux veilles, on voit les vues gagnées.

| Champ | Type | Sens | Correspondance |
|---|---|---|---|
| `contenu_id` | entier → `contenus` | Le contenu | |
| `veille_id` | entier → `veilles` | La veille | |
| `vues` | entier | Vues au jour du relevé | TikTok `playCount`, Instagram `videoPlayCount`, YouTube `vues`, X `viewCount` |
| `likes` | entier | J'aime | `diggCount`, `likesCount`, `likes`, `likeCount` |
| `commentaires` | entier | Nombre de commentaires | `commentCount`, `commentsCount`, `commentaires`, `replyCount` |
| `partages` | entier | Partages ou retweets | `shareCount`, `sharesCount`, `retweetCount` |
| `enregistrements` | entier | Enregistrements | TikTok `collectCount`, X `bookmarkCount` |

Un champ vide = la plateforme ne le donne pas (jamais `0` à la place).

### 3.12 `etiquettes` : le classement d'un texte par le LLM

**Une ligne = un texte classé, pour une tâche, lors d'une veille.** Seuls les textes tirés pour la
veille sont classés (100 au plus par période pour les commentaires, 10 tweets).

| Champ | Type | Sens | Valeurs |
|---|---|---|---|
| `contenu_id` | entier → `contenus` | Le commentaire ou le tweet | |
| `veille_id` | entier → `veilles` | La veille où il a été classé | |
| `tache` | texte | Ce qu'on classe | `sentiment`, `intention` (commentaires), `nature` (tweets) |
| `valeur` | texte | Le classement | sentiment : `positif`, `negatif`, `neutre` ; intention : `oui`, `non` ; nature : `avis`, `actualite`, `autre` |
| `modele` | texte | LLM utilisé | `openai/gpt-oss-20b` |

Les parts de `kpis` (ex. 8 % de positifs) se recalculent à partir de cette table.

### 3.13 `top_videos` : les vidéos les plus vues d'une veille

**Une ligne = une place dans le classement affiché** (10 au plus).

| Champ | Type | Sens |
|---|---|---|
| `veille_id` | entier → `veilles` | La veille |
| `rang` | 1 à 10 | La place |
| `contenu_id` | entier → `contenus` | La vidéo |
| `vues` | entier | Vues au jour du relevé |
| `vues_par_jour` | entier | Vues ÷ jours depuis la publication |

### 3.14 `manquants` : ce qui n'a pas pu être calculé

**Une ligne = une donnée absente d'une veille, avec sa raison.**

| Champ | Type | Sens | Exemple |
|---|---|---|---|
| `veille_id` | entier → `veilles` | La veille | |
| `champ` | texte | Chemin du champ absent (`source.champ`), un bloc entier (`x`) ou `veille` | `tiktok.variation` |
| `raison` | texte | Pourquoi | `25 et 17 vidéos par période, minimum 20` |

### 3.15 `collectes` : le journal des collectes payantes

**Une ligne = un lancement d'un collecteur Apify**, même échoué. Sert à suivre le budget.

| Champ | Type | Sens |
|---|---|---|
| `run_id` | texte, clé | Identifiant Apify du lancement |
| `veille_id` | entier → `veilles` | Veille concernée (vide si elle n'a pas abouti) |
| `source` | texte | `tiktok_mois`, `instagram`, `x`, `x_precedent`… |
| `acteur` | texte | Collecteur Apify, ex. `clockworks/tiktok-scraper` |
| `statut` | texte | `SUCCEEDED`, `TIMED-OUT`… |
| `cout_usd` | décimal | Coût réel |
| `nb_resultats` | entier | Éléments collectés |
| `lance_le` | date et heure | Lancement |

### 3.16 `cycles` : les cycles du lundi et du jeudi

**Une ligne = un cycle.**

| Champ | Type | Sens |
|---|---|---|
| `id` | entier | Identifiant |
| `jour` | `lundi` ou `jeudi` | Le cycle |
| `debut`, `fin` | date et heure | Début et fin |
| `mode` | `standard` ou `large` | Volume des veilles |
| `bilan` | JSON | `nouveaux`, `actualises`, `ecartes`, `erreurs` |

## 4. Les vues

Les vues donnent **la dernière information de chaque sujet** sans requête compliquée. Ce sont les
seules sources de données d'ASTRA (avec `indicateurs`).

| Vue | Une ligne = | Champs |
|---|---|---|
| `v_sujets` | un sujet | `mot`, `categorie`, `suivi`, `detecte_le`, `label`, `score`, `verdict_serre` (score à moins de 0,2 de 0), `t0`, `predit_le`, `derniere_veille` |
| `v_dernieres_veilles` | un sujet | `veille_id`, `sujet_id`, `releve_le`, `mode` de sa veille la plus récente |
| `v_kpis` | un KPI de la dernière veille d'un sujet | `mot`, `categorie`, `releve_le`, `source`, `indicateur`, `libelle`, `unite`, `valeur`, `valeur_avant`, `variation`, `variation_pts`, `n`, `n_precedent`, `periode_jours`, `comparaison`, `attention` |
| `v_regions` | un pays d'un sujet | `mot`, `releve_le`, `iso`, `pays`, `interet`, `rang`, `periode` |
| `v_contenus` | une vidéo, un Reel ou un tweet | `mot`, `plateforme`, `type`, `url`, `titre`, `texte`, `publie_le`, `duree_s`, et ses chiffres à la dernière veille (`vues`, `likes`…) |
| `v_commentaires` | un commentaire YouTube | `mot`, `texte`, `publie_le`, `video_titre`, `video_url`, `sentiment`, `intention` (vides s'il n'a pas été classé) |
| `v_manquants` | une donnée absente de la dernière veille | `mot`, `releve_le`, `champ`, `raison` |
| `v_historique` | un KPI d'une veille, toutes dates | `mot`, `releve_le`, `source`, `indicateur`, `valeur` |

## 5. D'où vient chaque donnée

| Source | Table(s) |
|---|---|
| Sortie de `food-trend-watch` (`candidates_for_part2.json`, `trends_rejected.json`, `watchlist.json`) | `detections` |
| `GET /resultat/{mot}` : `sujet`, `categorie`, `detecte_le` | `sujets` |
| `prediction` | `predictions` |
| JSON entier | `veilles.resultat` |
| `veille.kpis.<source>.<champ>` | `kpis` (une ligne par champ, voir les 11 indicateurs) |
| `veille.kpis.google_trends.regions` | `regions` |
| `veille.top_videos` | `top_videos` (et `contenus`, `mesures`) |
| `manquants` | `manquants` |
| Fichier `ecartes.json` de l'API | `ecartes` |
| Données brutes d'une veille : TikTok, Instagram, X, YouTube (vidéos et commentaires) | `contenus`, `mesures` |
| Classements du LLM | `etiquettes` |
| Courbes Google Trends (cache de l'API) | `series_google` |
| Journal Apify (`runs.json`) | `collectes` |
| Bilans des cycles (`cycles/*.json`) | `cycles` |

**Données personnelles :** pour les contenus, on ne reprend **pas** `authorMeta`, `author`,
`ownerUsername`, `ownerFullName`, `ownerId`, `inReplyToUsername`, ni la chaîne YouTube.

## 6. ASTRA

ASTRA reçoit la question de l'utilisateur, écrit **une** requête `SELECT` sur les vues, puis répond.

Ce qu'il sait de la base :
- la liste des vues et de leurs champs (section 4), qu'il peut aussi lire dans la base
  (`COMMENT ON` sur chaque table et vue) ;
- la table `indicateurs` : ce qu'il peut mesurer, l'unité et la question associée.

Ses règles :
1. **Uniquement les données de la base.** Si la question porte sur une donnée absente (note, prix,
   ingrédient, ventes), il répond qu'il n'a pas cette donnée.
2. **Question floue → il propose 2 ou 3 questions précises**, construites à partir de `indicateurs.question`.
3. **Chaque chiffre de la réponse vient du résultat de la requête** (vérifié en Python).
4. Il donne la taille de l'échantillon (`n`) et la réserve (`attention`) avec un KPI, et il ne
   compare pas des variations de sources différentes.

Exemples :

| Question | Requête |
|---|---|
| Quel sujet a le plus de commentaires positifs ? | `SELECT mot, valeur, n FROM v_kpis WHERE indicateur = 'part_positifs_6m' ORDER BY valeur DESC LIMIT 3;` |
| Quels sont les buzz ? | `SELECT mot, score, verdict_serre, t0 FROM v_sujets WHERE label = 'buzz';` |
| Où cherche-t-on le plus dot cake ? | `SELECT pays, interet FROM v_regions WHERE mot = 'dot cake' ORDER BY rang LIMIT 5;` |
| Quelle vidéo a le plus de vues ? | `SELECT mot, plateforme, titre, url, vues FROM v_contenus ORDER BY vues DESC NULLS LAST LIMIT 1;` |
| Que reproche-t-on à dot cake ? | `SELECT texte FROM v_commentaires WHERE mot = 'dot cake' AND sentiment = 'negatif' LIMIT 15;` |
| Qu'est-ce qui marche au Canada ? | `SELECT mot, interet FROM v_regions WHERE iso = 'CA' ORDER BY interet DESC;` |

Exemple de question floue : « Quel plat est le plus apprécié ? ». ASTRA propose : « le plus de
commentaires positifs sur YouTube », « le plus de vues TikTok », ou « le plus de gens qui veulent
l'essayer ».

**Le rôle `astra_lecture`** (en bas de `schema.sql`) peut lire les vues et `indicateurs`, et
rien d'autre. Testé : la lecture des tables est refusée (`permission denied`), toute écriture est
refusée, et une requête de plus de 5 secondes est coupée. La vraie protection est l'absence de
droits sur les tables ; le mode lecture seule et la limite de 5 s sont aussi à appliquer dans le
code d'ASTRA, car une session peut les modifier.

## 7. Installer

1. Créer une base PostgreSQL 16 (Neon), **séparée** de celle du monolithe (la table `veilles` existe des deux côtés).
   Donner les adresses directes (pas « -pooler »), avec `sslmode=require` : le délai de 5 s d'ASTRA doit tenir.
2. Exécuter le schéma : `psql "$DATABASE_URL" -f db/schema.sql`
3. Créer le rôle d'ASTRA avec les commandes en bas de `schema.sql`, avec un vrai mot de passe.
4. Donner deux adresses de connexion, dans le `.env` :
   - `DATABASE_URL` : écriture, pour l'API (`postgresql://…`) ;
   - `ASTRA_DATABASE_URL` : lecture seule, pour ASTRA.
5. Charger les données existantes : `python db/charger.py --dossier CHEMIN` (sans appel externe).
   Ensuite, chaque cycle du lundi et du jeudi met la base à jour tout seul.
   Pour développer sans la base en ligne : `python db/base_locale.py`, voir [TRAVAIL_A_DEUX.md](TRAVAIL_A_DEUX.md).

## 8. Limites

- **L'historique commence au 1er décembre 2026** : avant, une seule veille par sujet.
- **Les commentaires YouTube n'ont pas d'identifiant** dans nos données : l'empreinte (vidéo + date
  + texte) peut fusionner deux commentaires identiques publiés à la même seconde.
- **Les KPI des anciennes veilles n'ont pas de colonne `attention` propre** quand l'API n'en donnait
  pas : la vue `v_kpis` utilise alors `indicateurs.limites`.
- **Volume** : environ 20 000 commentaires par sujet et par veille en mode large. Sans souci pour
  PostgreSQL ; si les volumes grandissent, ajouter des index sur `contenus (sujet_id, type)` et
  `mesures (veille_id)`.
