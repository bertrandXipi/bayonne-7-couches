# Bayonne en 7 couches — lire une ville comme un urbaniste

Un récit scrollable qui décompose Bayonne (puis toute ville française au choix) en 7 couches SIG — fond, voirie, sols, bâti en 3D, verdure, transports, risques — avec des données 100 % ouvertes.


## Mission (longue, en autonomie)
Inspiration : la méthode d'analyse urbaine en 7 couches SIG de @milan_janosov / Urban Design Lab (fond de carte, réseau routier, occupation des sols, forme bâtie et densité, espaces verts, transports et accessibilité, risques et environnement). Voir aussi la fiche Global Building Atlas (2026-11/2026-11-01-tweet-de-milan-janosov-the-technical-paper-behind-the-global.md).
Objectif : une expérience « scrollytelling » spectaculaire où les 7 couches de Bayonne s'empilent en 3D isométrique, une par une, avec des chiffres qui surprennent.
1. Données ouvertes : OSM (Overpass, export anonyme), IGN BD TOPO (bâti + hauteurs), Corine Land Cover / OCS GE, INSEE carroyé (densité), GTFS Txik Txak, Géorisques (inondation, submersion), BD ALTI. Licence de chacune dans SOURCES.md.
2. Pipeline Python (geopandas/osmnx) reproductible qui produit les 7 couches pour n'importe quelle commune française à partir de son code INSEE.
3. Page web : défilement qui empile les couches en 3D (deck.gl / MapLibre), indicateurs par couche (« 12 % de la ville est à moins de 5 min d'un arbre… »), carte d'accessibilité à 10 min à pied, zone inondable superposée au bâti.
4. Générateur : choisir une autre ville (Biarritz, Anglet, Pau, Jaca côté Espagne si données dispo) et obtenir la même analyse + une affiche A2 « Ma ville en 7 couches » en PDF + images carrousel.
5. Tests du pipeline, accessibilité, performance mobile.

## Règles (non négociables)
- Tu travailles en autonomie complète, sans poser de question : quand un choix se présente, prends la décision la plus raisonnable, note-la dans RAPPORT-CLOUD.md et continue.
- Travail uniquement sur la branche `claude/bayonne-7-couches` (déjà créée). Commits fréquents et petits. Tu peux pousser cette branche sur le dépôt GitHub PRIVÉ `bertrandXipi/bayonne-7-couches` (déjà configuré en `origin`). Jamais de merge dans main, jamais de dépôt public, jamais de changement de visibilité.
- Aucune mise en ligne : pas de déploiement, pas de publication, pas de GitHub Pages, Vercel, Netlify, etc.
- N'envoie aucun message (e-mail, Slack, réseaux sociaux, Discord…).
- Aucune API payante, aucune clé API, aucune API Gemini, aucun GPU loué, aucun achat, aucune inscription à un service.
- Données ouvertes et gratuites seulement (téléchargement anonyme), en citant chaque source et sa licence dans `SOURCES.md`.
- Ne supprime rien en dehors de ce dossier ; dans ce dossier, préfère déplacer vers `_archive/` plutôt que supprimer.
- Ne lis jamais `.env`, trousseaux ou identifiants.
- Qualité production : tests automatisés, accessibilité (contrastes, clavier, lecteur d'écran), performance mobile (vise Lighthouse ≥ 90), responsive, FR/EN/ES si pertinent.
- À la fin (ou si tu es bloqué), écris `RAPPORT-CLOUD.md` : ce qui est fait, comment le lancer en local, captures/vidéos produites et où, ce qui reste, les décisions à prendre par Bertrand. Commit + push de la branche.
- Si tu termines avant d'avoir épuisé les idées, approfondis : finitions visuelles, vidéos verticales 9:16 de démonstration (rendu local, ex. Playwright + ffmpeg), mode partage (image OG générée), puis recommence la boucle qualité.


_Projet créé le 2026-11-02 à partir de la veille du week-end._
