-- Migration 002 : réserves des indicateurs (limites) réécrites en phrases claires,
-- lisibles seules par un manager. Utilisées par ASTRA et les briefs.
-- Appliquer : psql "$DATABASE_URL" -f db/migrations/002_limites_lisibles.sql (relançable).
BEGIN;
UPDATE indicateurs SET limites = 'C''est un indice de 0 à 100 par rapport au pic de la période, pas un nombre de recherches. Mesuré sur 3 jours seulement, il peut beaucoup varier.' WHERE code = 'google_trends.interet_moyen_3j';
UPDATE indicateurs SET limites = 'Les vues sont comptées le jour du relevé : les vidéos les plus récentes ont eu moins de temps pour en faire. La recherche TikTok ne renvoie pas toujours les mêmes vidéos.' WHERE code = 'tiktok.vues_nouvelles_videos_7j';
UPDATE indicateurs SET limites = 'Plus cette part est élevée, plus l''intérêt repose sur une seule vidéo, et plus il est fragile.' WHERE code = 'tiktok.part_vues_top_video';
UPDATE indicateurs SET limites = 'Calculé seulement sur les vidéos publiées dans les 7 derniers jours.' WHERE code = 'tiktok.taux_enregistrement';
UPDATE indicateurs SET limites = 'Ne compte que les Reels qu''Instagram met en avant sur le hashtag, pas tous les Reels publiés.' WHERE code = 'instagram.reels_populaires_90j';
UPDATE indicateurs SET limites = 'Calculé sur quelques dizaines de Reels seulement : à lire comme une indication.' WHERE code = 'instagram.part_reels_recents_90j';
UPDATE indicateurs SET limites = 'Calculé sur les vidéos les mieux classées par YouTube, pas sur toutes les vidéos du sujet.' WHERE code = 'youtube.taux_engagement_6m';
UPDATE indicateurs SET limites = 'Commentaires classés automatiquement par une IA, 100 au plus par période : à lire comme une indication.' WHERE code = 'youtube_commentaires.part_positifs_6m';
UPDATE indicateurs SET limites = 'Commentaires classés automatiquement par une IA, 100 au plus par période : à lire comme une indication.' WHERE code = 'youtube_commentaires.part_negatifs_6m';
UPDATE indicateurs SET limites = 'Compté à part des avis positifs et négatifs : ne pas additionner ces parts. Classement fait par une IA.' WHERE code = 'youtube_commentaires.part_intention_6m';
UPDATE indicateurs SET limites = 'Calculé sur 10 tweets au plus : simple indication.' WHERE code = 'x.part_avis';
COMMIT;
