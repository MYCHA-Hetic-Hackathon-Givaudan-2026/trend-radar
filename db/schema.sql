-- =====================================================================================
-- Forecastro : schéma de la base PostgreSQL (version 16 ou plus).
-- Documentation complète : docs/BASE_DE_DONNEES.md
--
-- Principes
--   1. Ne rien perdre : chaque veille garde son JSON complet (veilles.resultat), et chaque
--      contenu collecté garde ses chiffres à chaque relevé (mesures).
--   2. Ne rien écraser : une prédiction ou une veille de plus = une ligne de plus.
--   3. Pas de donnée personnelle : aucun nom ni identifiant d'auteur, textes anonymisés.
--   4. ASTRA ne lit que les vues v_… et la table indicateurs, avec un rôle en lecture seule.
-- À exécuter une fois, sur une base vide : psql "$DATABASE_URL" -f db/schema.sql
-- =====================================================================================

BEGIN;

-- ---------------------------------------------------------------------------------
-- 1. Sujets
-- ---------------------------------------------------------------------------------
CREATE TABLE sujets (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    mot             text NOT NULL,
    cle             text NOT NULL UNIQUE,
    categorie       text NOT NULL CHECK (categorie IN ('food', 'beverage')),
    suivi           boolean NOT NULL DEFAULT false,
    suivi_depuis    timestamptz,
    detecte_le      date NOT NULL,
    cree_le         timestamptz NOT NULL DEFAULT now(),
    CHECK (cle ~ '^[a-z0-9_]+$'),
    CHECK (suivi OR suivi_depuis IS NULL)
);
COMMENT ON TABLE sujets IS 'Un aliment ou une boisson étudié (une ligne par sujet).';
COMMENT ON COLUMN sujets.mot IS 'Mot-clé tel qu''affiché, en minuscules. Ex. : dot cake.';
COMMENT ON COLUMN sujets.cle IS 'Clé unique sans accent ni espace (dot_cake) : « Dot-Cake » et « dot cake » sont le même sujet.';
COMMENT ON COLUMN sujets.categorie IS 'food = aliment, beverage = boisson.';
COMMENT ON COLUMN sujets.suivi IS 'Vrai si un utilisateur suit ce sujet : sa veille est refaite le lundi et le jeudi.';
COMMENT ON COLUMN sujets.suivi_depuis IS 'Date à laquelle le suivi a commencé (vide si non suivi).';
COMMENT ON COLUMN sujets.detecte_le IS 'Jour de la première prédiction du sujet.';

-- ---------------------------------------------------------------------------------
-- 2. Détection des mots (Partie 1, food-trend-watch) : une ligne par sujet proposé
--    à chaque analyse, gardé ou écarté.
-- ---------------------------------------------------------------------------------
CREATE TABLE detections (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    analyse_le          timestamptz NOT NULL,
    nom                 text NOT NULL,
    categorie           text CHECK (categorie IN ('food', 'beverage')),
    description         text,
    raison              text,
    mots_cles           text[] NOT NULL DEFAULT '{}',
    mots_cles_youtube   text[] NOT NULL DEFAULT '{}',
    sources             text[] NOT NULL DEFAULT '{}',
    nb_sources          smallint,
    nb_mentions         integer,
    statut              text NOT NULL CHECK (statut IN ('pending_google_trends', 'watch_single_source', 'rejected')),
    raison_rejet        text,
    raison_exclusion    text,
    ce_qui_se_dit       text,
    origine             jsonb,
    preuves_urls        text[] NOT NULL DEFAULT '{}',
    envoye_forecastro   boolean NOT NULL DEFAULT false,
    sujet_id            bigint REFERENCES sujets(id)
);
COMMENT ON TABLE detections IS 'Sujets proposés par la détection du lundi (food-trend-watch), gardés ou écartés.';
COMMENT ON COLUMN detections.mots_cles IS 'Mots-clés Google Trends ; le premier est celui envoyé à Forecastro.';
COMMENT ON COLUMN detections.sources IS 'Plateformes où le sujet a été vu (tiktok, instagram, twitter, news_rss, food_trend_radar, wikipedia_check…).';
COMMENT ON COLUMN detections.statut IS 'pending_google_trends : au moins 2 sources ; watch_single_source : 1 source ; rejected : écarté.';
COMMENT ON COLUMN detections.raison_exclusion IS 'Pourquoi le sujet n''est pas nouveau : terme installé, saisonnier, marque, générique, mot-clé inutilisable.';
COMMENT ON COLUMN detections.ce_qui_se_dit IS 'Résumé en 2 phrases des publications, écrit par un LLM à partir des seules preuves.';
COMMENT ON COLUMN detections.origine IS 'Langues et pays cités dans les publications : {"langues": [...], "regions": [...]}.';
COMMENT ON COLUMN detections.envoye_forecastro IS 'Vrai si le mot a été envoyé à Forecastro (POST /cycle/lundi).';
COMMENT ON COLUMN detections.sujet_id IS 'Sujet Forecastro correspondant, une fois prédit.';

-- ---------------------------------------------------------------------------------
-- 3. Prédictions : une ligne par calcul (on garde les anciens, une seule est active)
-- ---------------------------------------------------------------------------------
CREATE TABLE predictions (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sujet_id        bigint NOT NULL REFERENCES sujets(id) ON DELETE CASCADE,
    calcule_le      timestamptz NOT NULL,
    label           text NOT NULL CHECK (label IN ('buzz', 'tendance')),
    score           double precision NOT NULL,
    t0              date NOT NULL,
    fin_fenetre     date NOT NULL,
    avertissements  text[] NOT NULL DEFAULT '{}',
    modele          text NOT NULL DEFAULT 'MiniRocket + Ridge',
    active          boolean NOT NULL DEFAULT true,
    CHECK (date_trunc('month', t0) = t0),
    CHECK (fin_fenetre > t0),
    CHECK ((label = 'buzz') = (score > 0))
);
CREATE UNIQUE INDEX predictions_une_active ON predictions (sujet_id) WHERE active;
COMMENT ON TABLE predictions IS 'Verdict buzz / tendance d''un sujet. Une ligne par calcul ; active = celle affichée.';
COMMENT ON COLUMN predictions.label IS 'buzz : l''intérêt va retomber ; tendance : il va durer.';
COMMENT ON COLUMN predictions.score IS 'Sortie du modèle. Positif = buzz, négatif = tendance. Ce n''est PAS une probabilité. Proche de 0 = verdict serré.';
COMMENT ON COLUMN predictions.t0 IS 'Mois du décollage des recherches Google (1er jour du mois).';
COMMENT ON COLUMN predictions.fin_fenetre IS 'Dernier jour de courbe lu par le modèle (fin du 2e mois après T0).';
COMMENT ON COLUMN predictions.avertissements IS 'Réserves sur la courbe, ex. : vague encore en cours.';
COMMENT ON COLUMN predictions.active IS 'Vrai pour la prédiction en vigueur (une seule par sujet).';

-- ---------------------------------------------------------------------------------
-- 4. Sujets écartés : jugés impossibles à prédire
-- ---------------------------------------------------------------------------------
CREATE TABLE ecartes (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    mot         text NOT NULL,
    cle         text NOT NULL,
    raison      text NOT NULL,
    ecarte_le   date NOT NULL,
    UNIQUE (cle, ecarte_le)
);
COMMENT ON TABLE ecartes IS 'Mots que Forecastro refuse de juger, avec la raison (marque, pas de décollage, saisonnier…). Un mot peut être réessayé plus tard.';

-- ---------------------------------------------------------------------------------
-- 5. Courbes Google Trends : un point par ligne
-- ---------------------------------------------------------------------------------
CREATE TABLE series_google (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sujet_id        bigint NOT NULL REFERENCES sujets(id) ON DELETE CASCADE,
    granularite     text NOT NULL CHECK (granularite IN ('mois', 'semaine', 'jour')),
    periode         text NOT NULL,
    telecharge_le   date NOT NULL,
    point           date NOT NULL,
    valeur          real NOT NULL CHECK (valeur BETWEEN 0 AND 100),
    partiel         boolean NOT NULL DEFAULT false,
    prediction_id   bigint REFERENCES predictions(id) ON DELETE SET NULL,
    UNIQUE (sujet_id, granularite, periode, telecharge_le, point)
);
COMMENT ON TABLE series_google IS 'Courbes de recherche Google Trends (monde, recherche web). 100 = le maximum de la période téléchargée.';
COMMENT ON COLUMN series_google.periode IS 'Période demandée à Google, ex. « 2004-01-01 2026-12-01 » ou « today 3-m ». Chaque téléchargement est remis à l''échelle par Google : ne comparer que des points d''une même période.';
COMMENT ON COLUMN series_google.partiel IS 'Vrai si le point n''est pas terminé (mois ou semaine en cours).';
COMMENT ON COLUMN series_google.prediction_id IS 'Prédiction calculée avec cette courbe (courbe hebdomadaire de la fenêtre).';

-- ---------------------------------------------------------------------------------
-- 6. Veilles : une ligne par relevé d'un sujet
-- ---------------------------------------------------------------------------------
CREATE TABLE veilles (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sujet_id        bigint NOT NULL REFERENCES sujets(id) ON DELETE CASCADE,
    releve_le       date NOT NULL,
    mode            text NOT NULL CHECK (mode IN ('standard', 'large')),
    cout_apify_usd  numeric(8, 4),
    resultat        jsonb NOT NULL,
    cree_le         timestamptz NOT NULL DEFAULT now(),
    UNIQUE (sujet_id, releve_le, mode)
);
COMMENT ON TABLE veilles IS 'Un relevé des réseaux pour un sujet. resultat garde la réponse complète de GET /resultat : rien n''est perdu.';
COMMENT ON COLUMN veilles.releve_le IS 'Jour de la collecte (UTC).';
COMMENT ON COLUMN veilles.mode IS 'standard (plafond 0,70 $) ou large (plafond 2 $).';
COMMENT ON COLUMN veilles.resultat IS 'JSON complet renvoyé par l''API pour ce relevé (prédiction, veille, manquants).';

-- ---------------------------------------------------------------------------------
-- 7. Indicateurs : la liste des KPI possibles, avec la question à laquelle chacun répond
-- ---------------------------------------------------------------------------------
CREATE TABLE indicateurs (
    code            text PRIMARY KEY,
    source          text NOT NULL,
    nom             text NOT NULL,
    libelle         text NOT NULL,
    unite           text NOT NULL CHECK (unite IN ('nombre', 'part', 'indice')),
    periode_jours   smallint NOT NULL,
    question        text NOT NULL,
    limites         text NOT NULL,
    UNIQUE (source, nom)
);
COMMENT ON TABLE indicateurs IS 'Référentiel des KPI. Sert à ASTRA pour savoir ce qu''il peut mesurer et pour guider l''utilisateur.';
COMMENT ON COLUMN indicateurs.unite IS 'nombre : compte ou total ; part : entre 0 et 1 (0,18 = 18 %) ; indice : intérêt Google de 0 à 100.';
COMMENT ON COLUMN indicateurs.question IS 'Question en français à laquelle ce KPI répond.';
COMMENT ON COLUMN indicateurs.limites IS 'Ce qu''il faut savoir avant de citer ce KPI.';

INSERT INTO indicateurs (code, source, nom, libelle, unite, periode_jours, question, limites) VALUES
('google_trends.interet_moyen_3j', 'google_trends', 'interet_moyen_3j', 'Intérêt Google sur 3 jours', 'indice', 3,
 'Les recherches Google montent-elles en ce moment ?', 'C''est un indice de 0 à 100 par rapport au pic de la période, pas un nombre de recherches. Mesuré sur 3 jours seulement, il peut beaucoup varier.'),
('tiktok.vues_nouvelles_videos_7j', 'tiktok', 'vues_nouvelles_videos_7j', 'Vues des vidéos TikTok publiées depuis 7 jours', 'nombre', 7,
 'Combien de vues font les nouvelles vidéos TikTok ?', 'Les vues sont comptées le jour du relevé : les vidéos les plus récentes ont eu moins de temps pour en faire. La recherche TikTok ne renvoie pas toujours les mêmes vidéos.'),
('tiktok.part_vues_top_video', 'tiktok', 'part_vues_top_video', 'Part des vues prise par la vidéo la plus vue', 'part', 7,
 'L''intérêt tient-il à une seule vidéo virale ?', 'Plus cette part est élevée, plus l''intérêt repose sur une seule vidéo, et plus il est fragile.'),
('tiktok.taux_enregistrement', 'tiktok', 'taux_enregistrement', 'Enregistrements par vue sur TikTok', 'part', 7,
 'Les gens gardent-ils la vidéo pour refaire la recette ?', 'Calculé seulement sur les vidéos publiées dans les 7 derniers jours.'),
('instagram.reels_populaires_90j', 'instagram', 'reels_populaires_90j', 'Reels populaires publiés depuis 90 jours', 'nombre', 90,
 'Le sujet se renouvelle-t-il sur Instagram ?', 'Ne compte que les Reels qu''Instagram met en avant sur le hashtag, pas tous les Reels publiés.'),
('instagram.part_reels_recents_90j', 'instagram', 'part_reels_recents_90j', 'Part des Reels mis en avant qui ont moins de 90 jours', 'part', 90,
 'Les Reels qui marchent sont-ils récents ?', 'Calculé sur quelques dizaines de Reels seulement : à lire comme une indication.'),
('youtube.taux_engagement_6m', 'youtube', 'taux_engagement_6m', 'Engagement YouTube : j''aime et commentaires par vue', 'part', 182,
 'Les vidéos YouTube font-elles réagir ?', 'Calculé sur les vidéos les mieux classées par YouTube, pas sur toutes les vidéos du sujet.'),
('youtube_commentaires.part_positifs_6m', 'youtube_commentaires', 'part_positifs_6m', 'Part de commentaires positifs', 'part', 182,
 'Les gens aiment-ils ce sujet ?', 'Commentaires classés automatiquement par une IA, 100 au plus par période : à lire comme une indication.'),
('youtube_commentaires.part_negatifs_6m', 'youtube_commentaires', 'part_negatifs_6m', 'Part de commentaires négatifs', 'part', 182,
 'Les gens critiquent-ils ce sujet ?', 'Commentaires classés automatiquement par une IA, 100 au plus par période : à lire comme une indication.'),
('youtube_commentaires.part_intention_6m', 'youtube_commentaires', 'part_intention_6m', 'Part des commentaires qui veulent essayer, acheter ou refaire', 'part', 182,
 'Les gens veulent-ils l''essayer ?', 'Compté à part des avis positifs et négatifs : ne pas additionner ces parts. Classement fait par une IA.'),
('x.part_avis', 'x', 'part_avis', 'Part de tweets donnant un avis personnel', 'part', 7,
 'Parle-t-on du sujet par expérience ou par actualité ?', 'Calculé sur 10 tweets au plus : simple indication.');

-- ---------------------------------------------------------------------------------
-- 8. KPI : un chiffre par ligne (format long, simple à classer et filtrer)
-- ---------------------------------------------------------------------------------
CREATE TABLE kpis (
    veille_id       bigint NOT NULL REFERENCES veilles(id) ON DELETE CASCADE,
    indicateur      text NOT NULL REFERENCES indicateurs(code),
    valeur          double precision NOT NULL,
    valeur_avant    double precision,
    variation       double precision,
    variation_pts   double precision,
    n               integer,
    n_precedent     integer,
    comparaison     text,
    attention       text,
    PRIMARY KEY (veille_id, indicateur),
    CHECK (variation IS NULL OR variation_pts IS NULL)
);
COMMENT ON TABLE kpis IS 'Les chiffres d''une veille, un par ligne. Une valeur absente n''a pas de ligne : sa raison est dans manquants.';
COMMENT ON COLUMN kpis.valeur IS 'Valeur de la période récente, dans l''unité de l''indicateur.';
COMMENT ON COLUMN kpis.valeur_avant IS 'Même mesure sur la période précédente de même durée.';
COMMENT ON COLUMN kpis.variation IS 'Évolution relative pour les nombres et indices : 0,125 = +12,5 %.';
COMMENT ON COLUMN kpis.variation_pts IS 'Écart en points, déjà sur 100, pour les parts : 9,1 = +9,1 points.';
COMMENT ON COLUMN kpis.n IS 'Nombre de contenus utilisés pour la période récente (taille de l''échantillon).';
COMMENT ON COLUMN kpis.comparaison IS 'Les deux périodes comparées, en toutes lettres.';
COMMENT ON COLUMN kpis.attention IS 'Piège de lecture à rappeler avec le chiffre.';

-- ---------------------------------------------------------------------------------
-- 9. Pays : intérêt Google par pays, à chaque veille
-- ---------------------------------------------------------------------------------
CREATE TABLE regions (
    veille_id   bigint NOT NULL REFERENCES veilles(id) ON DELETE CASCADE,
    iso         char(2) NOT NULL CHECK (iso ~ '^[A-Z]{2}$'),
    pays        text NOT NULL,
    interet     smallint NOT NULL CHECK (interet BETWEEN 1 AND 100),
    rang        smallint NOT NULL CHECK (rang >= 1),
    periode     text NOT NULL,
    PRIMARY KEY (veille_id, iso)
);
COMMENT ON TABLE regions IS 'Pays où le sujet est recherché sur Google, à chaque veille. Un pays absent n''a pas assez de recherches.';
COMMENT ON COLUMN regions.iso IS 'Code pays à 2 lettres (ISO 3166-1), fourni par Google.';
COMMENT ON COLUMN regions.pays IS 'Nom du pays tel que renvoyé par Google (en anglais).';
COMMENT ON COLUMN regions.interet IS '100 = le pays où le sujet pèse le plus dans les recherches. Relatif : ce n''est pas un nombre de recherches.';
COMMENT ON COLUMN regions.periode IS 'Période de mesure : « 3 mois » par défaut, « 12 mois » si 3 mois donnaient trop peu de recherches.';

-- ---------------------------------------------------------------------------------
-- 10. Contenus collectés : vidéos, Reels, tweets, commentaires (sans auteur)
-- ---------------------------------------------------------------------------------
CREATE TABLE contenus (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sujet_id            bigint NOT NULL REFERENCES sujets(id) ON DELETE CASCADE,
    plateforme          text NOT NULL CHECK (plateforme IN ('tiktok', 'instagram', 'youtube', 'x')),
    type                text NOT NULL CHECK (type IN ('video', 'reel', 'tweet', 'commentaire')),
    id_externe          text NOT NULL,
    parent_id           bigint REFERENCES contenus(id) ON DELETE CASCADE,
    url                 text CHECK (url IS NULL OR url ~ '^https://'),
    titre               text,
    texte               text,
    langue              text,
    publie_le           timestamptz,
    duree_s             integer CHECK (duree_s IS NULL OR duree_s >= 0),
    premiere_collecte   date NOT NULL,
    UNIQUE (sujet_id, plateforme, id_externe),
    CHECK ((type = 'commentaire') = (parent_id IS NOT NULL))
);
CREATE INDEX contenus_parent ON contenus (parent_id);
COMMENT ON TABLE contenus IS 'Chaque vidéo, Reel, tweet ou commentaire collecté. Aucun nom ni identifiant d''auteur : les @pseudos sont remplacés par « @… ».';
COMMENT ON COLUMN contenus.id_externe IS 'Identifiant sur la plateforme. Pour un commentaire YouTube sans identifiant : empreinte (vidéo + date + texte).';
COMMENT ON COLUMN contenus.parent_id IS 'Pour un commentaire : la vidéo commentée.';
COMMENT ON COLUMN contenus.titre IS 'Titre de la vidéo (YouTube).';
COMMENT ON COLUMN contenus.texte IS 'Texte anonymisé : légende, tweet ou commentaire.';
COMMENT ON COLUMN contenus.publie_le IS 'Date de publication sur la plateforme.';
COMMENT ON COLUMN contenus.premiere_collecte IS 'Jour où le contenu a été collecté pour la première fois.';

-- Chiffres d'un contenu à chaque veille (ils changent d'un relevé à l'autre)
CREATE TABLE mesures (
    contenu_id      bigint NOT NULL REFERENCES contenus(id) ON DELETE CASCADE,
    veille_id       bigint NOT NULL REFERENCES veilles(id) ON DELETE CASCADE,
    vues            bigint CHECK (vues >= 0),
    likes           bigint CHECK (likes >= 0),
    commentaires    bigint CHECK (commentaires >= 0),
    partages        bigint CHECK (partages >= 0),
    enregistrements bigint CHECK (enregistrements >= 0),
    PRIMARY KEY (contenu_id, veille_id)
);
COMMENT ON TABLE mesures IS 'Compteurs d''un contenu au jour d''une veille. Deux veilles = deux lignes : on voit les vues gagnées.';
COMMENT ON COLUMN mesures.vues IS 'Vues au jour du relevé (vide si la plateforme ne les donne pas).';
COMMENT ON COLUMN mesures.enregistrements IS 'Enregistrements ou favoris (TikTok).';

-- Classement d'un texte par le LLM
CREATE TABLE etiquettes (
    contenu_id  bigint NOT NULL REFERENCES contenus(id) ON DELETE CASCADE,
    veille_id   bigint NOT NULL REFERENCES veilles(id) ON DELETE CASCADE,
    tache       text NOT NULL CHECK (tache IN ('sentiment', 'intention', 'nature')),
    valeur      text NOT NULL,
    modele      text NOT NULL,
    PRIMARY KEY (contenu_id, veille_id, tache),
    CHECK ((tache = 'sentiment' AND valeur IN ('positif', 'negatif', 'neutre'))
        OR (tache = 'intention' AND valeur IN ('oui', 'non'))
        OR (tache = 'nature' AND valeur IN ('avis', 'actualite', 'autre')))
);
COMMENT ON TABLE etiquettes IS 'Classement d''un commentaire ou d''un tweet par le LLM. Seuls les textes tirés pour la veille sont classés (au plus 100 par période).';
COMMENT ON COLUMN etiquettes.tache IS 'sentiment (commentaires), intention (commentaires : veut essayer, acheter, refaire), nature (tweets : avis, actualité, autre).';
COMMENT ON COLUMN etiquettes.modele IS 'LLM utilisé, ex. openai/gpt-oss-20b.';

-- Les 10 vidéos les plus vues affichées dans une veille
CREATE TABLE top_videos (
    veille_id       bigint NOT NULL REFERENCES veilles(id) ON DELETE CASCADE,
    rang            smallint NOT NULL CHECK (rang BETWEEN 1 AND 10),
    contenu_id      bigint NOT NULL REFERENCES contenus(id) ON DELETE CASCADE,
    vues            bigint NOT NULL,
    vues_par_jour   bigint NOT NULL,
    PRIMARY KEY (veille_id, rang)
);
COMMENT ON TABLE top_videos IS 'Classement des vidéos les plus vues (moins de 2 ans) tel qu''affiché pour une veille.';

-- ---------------------------------------------------------------------------------
-- 11. Ce qui n'a pas pu être calculé
-- ---------------------------------------------------------------------------------
CREATE TABLE manquants (
    veille_id   bigint NOT NULL REFERENCES veilles(id) ON DELETE CASCADE,
    champ       text NOT NULL,
    raison      text NOT NULL,
    PRIMARY KEY (veille_id, champ)
);
COMMENT ON TABLE manquants IS 'Données absentes d''une veille et leur raison. Ex. : tiktok.variation, moins de 20 vidéos par période.';

-- ---------------------------------------------------------------------------------
-- 12. Journal technique : collectes payantes et cycles
-- ---------------------------------------------------------------------------------
CREATE TABLE collectes (
    run_id          text PRIMARY KEY,
    veille_id       bigint REFERENCES veilles(id) ON DELETE SET NULL,
    source          text NOT NULL,
    acteur          text NOT NULL,
    statut          text,
    cout_usd        numeric(8, 4),
    nb_resultats    integer,
    lance_le        timestamptz NOT NULL
);
COMMENT ON TABLE collectes IS 'Chaque lancement d''un collecteur Apify, même échoué : suivi du budget.';

CREATE TABLE cycles (
    id      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    jour    text NOT NULL CHECK (jour IN ('lundi', 'jeudi')),
    debut   timestamptz NOT NULL,
    fin     timestamptz,
    mode    text NOT NULL CHECK (mode IN ('standard', 'large')),
    bilan   jsonb
);
COMMENT ON TABLE cycles IS 'Chaque cycle du lundi ou du jeudi et son bilan (nouveaux, actualisés, écartés, erreurs).';

-- =====================================================================================
-- Vues pour ASTRA et pour le front : toujours la dernière information de chaque sujet
-- =====================================================================================
CREATE VIEW v_sujets AS
SELECT s.id AS sujet_id, s.mot, s.categorie, s.suivi, s.detecte_le,
       p.label, p.score, abs(p.score) < 0.2 AS verdict_serre, p.t0, p.calcule_le AS predit_le,
       v.releve_le AS derniere_veille
FROM sujets s
LEFT JOIN predictions p ON p.sujet_id = s.id AND p.active
LEFT JOIN LATERAL (SELECT releve_le FROM veilles WHERE sujet_id = s.id
                   ORDER BY releve_le DESC, cree_le DESC LIMIT 1) v ON true;
COMMENT ON VIEW v_sujets IS 'Une ligne par sujet : verdict en vigueur et date de la dernière veille.';

CREATE VIEW v_dernieres_veilles AS
SELECT DISTINCT ON (sujet_id) id AS veille_id, sujet_id, releve_le, mode
FROM veilles ORDER BY sujet_id, releve_le DESC, cree_le DESC;
COMMENT ON VIEW v_dernieres_veilles IS 'La veille la plus récente de chaque sujet.';

CREATE VIEW v_kpis AS
SELECT s.mot, s.categorie, d.releve_le, i.source, i.nom AS indicateur, i.libelle, i.unite,
       k.valeur, k.valeur_avant, k.variation, k.variation_pts, k.n, k.n_precedent,
       i.periode_jours, k.comparaison, coalesce(k.attention, i.limites) AS attention
FROM kpis k
JOIN v_dernieres_veilles d ON d.veille_id = k.veille_id
JOIN sujets s ON s.id = d.sujet_id
JOIN indicateurs i ON i.code = k.indicateur;
COMMENT ON VIEW v_kpis IS 'Les KPI de la dernière veille de chaque sujet, un par ligne, avec leur libellé et leur réserve.';

CREATE VIEW v_regions AS
SELECT s.mot, d.releve_le, r.iso, r.pays, r.interet, r.rang, r.periode
FROM regions r
JOIN v_dernieres_veilles d ON d.veille_id = r.veille_id
JOIN sujets s ON s.id = d.sujet_id;
COMMENT ON VIEW v_regions IS 'Pays où chaque sujet est recherché, à sa dernière veille.';

CREATE VIEW v_contenus AS
SELECT s.mot, c.id AS contenu_id, c.plateforme, c.type, c.url, c.titre, c.texte, c.langue,
       c.publie_le, c.duree_s, m.vues, m.likes, m.commentaires, m.partages, m.enregistrements,
       d.releve_le
FROM contenus c
JOIN sujets s ON s.id = c.sujet_id
JOIN v_dernieres_veilles d ON d.sujet_id = c.sujet_id
LEFT JOIN mesures m ON m.contenu_id = c.id AND m.veille_id = d.veille_id
WHERE c.type <> 'commentaire';
COMMENT ON VIEW v_contenus IS 'Vidéos, Reels et tweets de chaque sujet avec leurs chiffres à la dernière veille.';

CREATE VIEW v_commentaires AS
SELECT s.mot, c.id AS contenu_id, c.texte, c.publie_le, v.titre AS video_titre, v.url AS video_url,
       se.valeur AS sentiment, it.valeur AS intention
FROM contenus c
JOIN sujets s ON s.id = c.sujet_id
JOIN contenus v ON v.id = c.parent_id
LEFT JOIN v_dernieres_veilles d ON d.sujet_id = c.sujet_id
LEFT JOIN etiquettes se ON se.contenu_id = c.id AND se.veille_id = d.veille_id AND se.tache = 'sentiment'
LEFT JOIN etiquettes it ON it.contenu_id = c.id AND it.veille_id = d.veille_id AND it.tache = 'intention'
WHERE c.type = 'commentaire';
COMMENT ON VIEW v_commentaires IS 'Commentaires YouTube anonymisés ; sentiment et intention seulement pour ceux classés à la dernière veille.';

CREATE VIEW v_manquants AS
SELECT s.mot, d.releve_le, m.champ, m.raison
FROM manquants m
JOIN v_dernieres_veilles d ON d.veille_id = m.veille_id
JOIN sujets s ON s.id = d.sujet_id;
COMMENT ON VIEW v_manquants IS 'Ce qui manque à la dernière veille de chaque sujet, et pourquoi.';

CREATE VIEW v_historique AS
SELECT s.mot, v.releve_le, i.source, i.nom AS indicateur, k.valeur
FROM kpis k JOIN veilles v ON v.id = k.veille_id JOIN sujets s ON s.id = v.sujet_id
JOIN indicateurs i ON i.code = k.indicateur;
COMMENT ON VIEW v_historique IS 'Tous les KPI de toutes les veilles : pour voir l''évolution d''un sujet.';

COMMIT;

-- =====================================================================================
-- Rôle d'ASTRA : lecture seule, sur les vues et le référentiel uniquement.
-- À exécuter par l'administrateur, en remplaçant le mot de passe :
--   CREATE ROLE astra_lecture LOGIN PASSWORD '…';
--   GRANT CONNECT ON DATABASE <base> TO astra_lecture;
--   GRANT USAGE ON SCHEMA public TO astra_lecture;
--   GRANT SELECT ON indicateurs, v_sujets, v_dernieres_veilles, v_kpis, v_regions,
--                   v_contenus, v_commentaires, v_manquants, v_historique TO astra_lecture;
--   ALTER ROLE astra_lecture SET statement_timeout = '5s';
--   ALTER ROLE astra_lecture SET default_transaction_read_only = on;
-- =====================================================================================
