"""Ce que chaque public attend d'un brief : ses sections (dans l'ordre) et la consigne de rédaction.

Pour changer un titre ou ajouter une section : c'est ICI. La clé de section (ex. "synthese") est
celle que le LLM doit remplir dans sa réponse JSON ; le titre est ce que voit l'utilisateur.
"""

PUBLICS = {
    "managers": {
        "nom": "Managers",
        "role": "un manager qui doit décider vite s'il faut investir du temps ou de l'argent sur ce sujet",
        "sections": [
            ("synthese", "En bref",
             "Le verdict (buzz : l'intérêt va retomber ; tendance : il va durer), depuis quand le sujet "
             "a décollé (T0), et ce que cela implique, en 1 ou 2 points."),
            ("chiffres", "Les chiffres qui comptent",
             "Les 3 ou 4 indicateurs les plus parlants, chacun avec sa taille d'échantillon (n) et sa réserve. "
             "Privilégie ce qui dit si l'intérêt dure ou retombe : avis et envie d'essayer dans les "
             "commentaires YouTube (et leur évolution), intérêt Google, vues des nouvelles vidéos TikTok."),
            ("risques", "Risques et incertitudes",
             "Ce qui pourrait rendre la lecture fausse : verdict serré, données manquantes, petits échantillons."),
            ("decision", "Recommandation",
             "Une recommandation claire (agir maintenant, tester, surveiller, ne pas investir), justifiée "
             "par le verdict et les chiffres ci-dessus. Un buzz justifie une action courte, pas un investissement long."),
        ],
    },
    "commerciaux": {
        "nom": "Commerciaux",
        "role": "un commercial qui va parler de ce sujet à des clients (marques, industriels)",
        "sections": [
            ("message", "Le message à porter",
             "En 1 ou 2 points, ce qu'il faut dire au client sur ce sujet, en langage simple."),
            ("marches", "Où en parler",
             "Les pays où l'on cherche le plus le sujet (indice d'intérêt Google de 0 à 100), s'ils sont connus."),
            ("preuves", "Preuves à montrer",
             "Les chiffres et contenus concrets à citer en rendez-vous (vidéos les plus vues, indicateurs), "
             "avec leur source."),
            ("vigilance", "À ne pas promettre",
             "Ce qu'il ne faut pas affirmer au client : durée d'un buzz, chiffres fragiles, données absentes."),
        ],
    },
    "creatifs": {
        "nom": "Équipes créatives",
        "role": "une équipe créative (marketing, design, contenu) qui cherche de l'inspiration sur ce sujet",
        "sections": [
            ("univers", "L'univers du sujet",
             "Ce que montrent les contenus les plus vus : à quoi ressemble le sujet, son ambiance, ses usages."),
            ("ressenti", "Ce que les gens aiment ou reprochent",
             "D'après les commentaires (sans nom ni pseudo) et leurs parts de positifs, négatifs, intention d'essayer."),
            ("formats", "Formats et plateformes qui marchent",
             "Les plateformes et formats où le sujet circule le mieux, d'après les indicateurs et contenus."),
            ("pistes", "Pistes créatives",
             "2 ou 3 idées de contenus ou d'angles, présentées comme des idées, sans aucun chiffre."),
        ],
    },
}
